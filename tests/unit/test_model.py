"""Unit tests of the plant physics model (no PLC, no network, faster than real time)."""

import pytest

from cell import iomap
from cell.plant.model import DelayedBool, PlantModel, PlantParams

DT = 0.005


def run(m: PlantModel, seconds: float, keep_writing: bool = True) -> None:
    """Advance the model; optionally refresh the outputs like a polling master would."""
    for _ in range(int(round(seconds / DT))):
        if keep_writing:
            m.write_coils(0, list(m.coils))
        m.step(DT)


def set_out(m: PlantModel, **kw) -> None:
    for name, val in kw.items():
        sig = iomap.BY_NAME[name]
        if sig.table == "co":
            m.write_coils(sig.index, [val])
        else:
            m.write_hregs(sig.index, [val])


def di(m: PlantModel, name: str) -> bool:
    return m.discrete_inputs()[iomap.BY_NAME[name].index]


def ir(m: PlantModel, name: str) -> int:
    return m.input_registers()[iomap.BY_NAME[name].index]


@pytest.fixture
def m():
    p = PlantParams(loadcell_noise_g=0.0)
    return PlantModel(p, seed=3)


def running(m: PlantModel, pct: float = 50.0) -> None:
    set_out(m, m1_run=True, speed_ref_mv=int(pct * 100))


# ------------------------------------------------------------ drive
def test_drive_reaches_speed_with_droop(m):
    running(m, 50.0)
    run(m, 2.0)
    # empty belt: only the friction droop
    assert m.speed == pytest.approx(0.5 * (1 - m.p.droop_base), rel=0.01)
    assert di(m, "m1_run_fb")


def test_load_increases_droop(m):
    running(m, 50.0)
    run(m, 2.0)
    v_empty = m.speed
    m.add_item(1000.0, x=0.3)
    m.add_item(1000.0, x=0.6)
    run(m, 0.6)
    assert m.speed < v_empty * 0.95  # 2 kg -> 8 % extra droop


def test_speed_response_is_first_order(m):
    running(m, 100.0)
    run(m, m.p.tau_drive)
    target = 1.0 * (1 - m.p.droop_base)
    assert m.speed == pytest.approx(target * 0.632, rel=0.05)


def test_run_feedback_has_delay(m):
    running(m)
    run(m, 0.02)
    assert not di(m, "m1_run_fb")
    run(m, 0.05)
    assert di(m, "m1_run_fb")


def test_estop_removes_drive_power_regardless_of_plc(m):
    running(m)
    run(m, 1.0)
    m.panel.estop_pressed = True
    run(m, 1.0)
    assert m.coils[iomap.BY_NAME["m1_run"].index]  # PLC still commands run ...
    assert not m.drive_powered  # ... but the safety relay cut the power
    assert m.speed < 0.001  # coasted to a stop (< 1 mm/s)
    assert not di(m, "estop_ok")
    assert not di(m, "m1_run_fb")


def test_overload_trips_drive(m):
    running(m)
    run(m, 1.0)
    m.faults.overload = True
    run(m, 0.5)
    assert not m.drive_powered
    assert not di(m, "m1_ol_ok")


def test_broken_feedback_wire(m):
    m.faults.run_fb_broken = True
    running(m)
    run(m, 1.0)
    assert m.drive_powered and not di(m, "m1_run_fb")


# ------------------------------------------------------- items, sensors
def test_item_travels_and_lands_in_accept_bin(m):
    running(m, 50.0)
    run(m, 1.0)
    m.add_item(500.0)
    run(m, 5.0)
    assert not m.items and [it.weight_g for it in m.accepted] == [500.0]


def test_photo_eye_follows_item_with_delay():
    p = PlantParams(pe_delay=0.010)
    m = PlantModel(p)
    m.add_item(500.0, x=p.x_pe_scan)  # centred on the eye
    m.step(DT)
    assert not di(m, "pe_scan")  # 5 ms < 10 ms response time
    m.step(DT)
    assert di(m, "pe_scan")


def test_photo_eye_blocked_time_matches_geometry(m):
    running(m, 50.0)
    run(m, 2.0)
    v = m.speed
    m.add_item(500.0, x=0.3)
    t_on = t_off = None
    for _ in range(int(2.0 / DT)):
        m.write_coils(0, list(m.coils))
        m.step(DT)
        if di(m, "pe_scan") and t_on is None:
            t_on = m.t
        if t_on is not None and not di(m, "pe_scan") and t_off is None:
            t_off = m.t
    assert t_on is not None and t_off is not None
    assert t_off - t_on == pytest.approx(m.p.item_length / v, abs=2 * DT)


def test_load_cell_reads_item_weight_in_4_20ma(m):
    m.add_item(800.0, x=m.p.scale_center)
    run(m, 0.3)
    ua = ir(m, "weight_ua")
    assert iomap.value_from_ua(ua, iomap.WEIGHT_FULL_SCALE_G) == pytest.approx(800.0, abs=1.0)
    assert 4000 <= ua <= 20000


def test_empty_scale_reads_4ma(m):
    run(m, 0.2)
    assert ir(m, "weight_ua") == 4000


def test_tachometer_scaling(m):
    running(m, 50.0)
    run(m, 2.0)
    mm_s = iomap.value_from_ua(ir(m, "speed_ua"), iomap.SPEED_FULL_SCALE_MM_S)
    assert mm_s == pytest.approx(m.speed * 1000.0, abs=1.0)


# ------------------------------------------------------------ feeder
def test_feeder_one_item_per_rising_edge(m):
    m.weight_queue = [510.0, 520.0]
    set_out(m, feeder_release=True)
    run(m, 0.5)
    assert len(m.items) == 1 and m.items[0].weight_g == 510.0
    set_out(m, feeder_release=False)
    run(m, 0.05)
    set_out(m, feeder_release=True)
    run(m, 0.05)
    assert len(m.items) == 1  # second item refused: feed point still occupied


def test_feeder_exclusive_queue_runs_empty(m):
    m.weight_queue = [500.0]
    m.queue_only = True
    for _ in range(3):
        set_out(m, feeder_release=True)
        run(m, 0.05)
        set_out(m, feeder_release=False)
        run(m, 0.05)
        m.items.clear()
    assert m.weight_queue == []
    assert len(m.accepted) + len(m.rejected) == 0


# ------------------------------------------------------------ pusher
def test_pusher_stroke_and_reed_switches(m):
    assert di(m, "div_retracted") and not di(m, "div_extended")
    set_out(m, div_extend=True)
    run(m, m.p.stroke_time / 2)
    assert not di(m, "div_retracted") and not di(m, "div_extended")
    run(m, m.p.stroke_time)
    assert di(m, "div_extended")
    set_out(m, div_extend=False)
    run(m, m.p.stroke_time * 1.2)
    assert di(m, "div_retracted")


def test_pusher_rejects_item_and_chute_confirms(m):
    m.add_item(380.0, x=m.p.pusher_center)
    set_out(m, div_extend=True)
    seen = False
    for _ in range(int(0.6 / DT)):
        m.write_coils(0, list(m.coils))
        m.step(DT)
        seen |= di(m, "pe_reject")
    assert not m.items and [it.weight_g for it in m.rejected] == [380.0]
    assert seen


def test_pusher_needs_air_and_spring_returns(m):
    m.faults.air_loss = True
    set_out(m, div_extend=True)
    run(m, 0.5)
    assert di(m, "div_retracted") and not di(m, "air_ok")
    m.faults.air_loss = False
    run(m, 0.5)
    assert di(m, "div_extended")
    m.faults.air_loss = True  # air lost while extended: spring pulls it back
    run(m, 0.5)
    assert di(m, "div_retracted")


def test_estop_dumps_pusher_valve(m):
    set_out(m, div_extend=True)
    run(m, 0.5)
    m.panel.estop_pressed = True
    run(m, 0.5)
    assert di(m, "div_retracted")


# ------------------------------------------------------------ faults
def test_jam_stops_item_and_queues_followers(m):
    running(m, 50.0)
    run(m, 1.5)
    m.faults.jam_x = 0.80
    m.add_item(500.0, x=0.40)
    run(m, 2.0)
    assert m.items[0].jammed
    assert m.items[0].x + m.p.item_length / 2 == pytest.approx(0.80, abs=0.01)
    m.add_item(500.0, x=0.30)
    run(m, 2.0)
    xs = sorted(it.x for it in m.items)
    assert xs[1] - xs[0] == pytest.approx(m.p.item_length, abs=1e-6)  # stacked behind


def test_stuck_sensor_overrides_physics(m):
    m.faults.stuck["pe_scan"] = True
    run(m, 0.1)
    assert di(m, "pe_scan")
    m.faults.stuck["pe_scan"] = False
    m.add_item(500.0, x=m.p.x_pe_scan)
    run(m, 0.1)
    assert not di(m, "pe_scan")


def test_analog_dropout_reads_zero_current(m):
    m.add_item(500.0, x=m.p.scale_center)
    run(m, 0.2)
    m.faults.analog_dropout = {"weight_ua"}
    assert ir(m, "weight_ua") == 0  # below 3.6 mA -> wire break for the PLC
    assert ir(m, "speed_ua") >= 4000


def test_comm_watchdog_clears_outputs(m):
    running(m)
    run(m, 1.0, keep_writing=True)
    assert m.drive_powered
    run(m, m.p.comm_watchdog + 0.1, keep_writing=False)
    assert not m.outputs_valid() and not m.drive_powered


def test_io_freeze_stops_heartbeat_and_ignores_writes(m):
    run(m, 0.2)
    hb = ir(m, "io_heartbeat")
    assert hb > 0
    m.faults.io_freeze = True
    run(m, 0.5)
    assert ir(m, "io_heartbeat") == hb
    set_out(m, m1_run=True)
    assert not m.coils[iomap.BY_NAME["m1_run"].index]


def test_panel_maps_nc_contacts(m):
    assert di(m, "pb_stop_ok") and di(m, "estop_ok") and di(m, "guard_closed")
    m.panel.stop_pressed = True
    m.panel.guard_open = True
    assert not di(m, "pb_stop_ok") and not di(m, "guard_closed")


def test_delayed_bool():
    d = DelayedBool(0.01)
    assert d.update(True, 0.005) is False
    assert d.update(True, 0.005) is True
    assert d.update(False, 0.004) is True
    assert d.update(True, 0.004) is True  # glitch shorter than the delay is filtered
    assert d.update(True, 0.02) is True


# ------------------------------------------------ reject take-away M2, bin
def test_m2_contactor_feedback_and_overload(m):
    set_out(m, m2_run=True)
    run(m, 0.02)
    assert m.m2_powered and not di(m, "m2_run_fb")  # auxiliary contact delay
    run(m, 0.1)
    assert di(m, "m2_run_fb") and di(m, "m2_ol_ok")
    m.faults.m2_overload = True
    run(m, 0.01)
    assert not m.m2_powered and not di(m, "m2_run_fb") and not di(m, "m2_ol_ok")


def test_m2_powered_through_safety_relay(m):
    set_out(m, m2_run=True)
    run(m, 0.2)
    m.panel.estop_pressed = True
    run(m, 0.01)
    assert m.coils[iomap.BY_NAME["m2_run"].index] and not m.m2_powered


def test_m2_broken_feedback_wire(m):
    m.faults.m2_run_fb_broken = True
    set_out(m, m2_run=True)
    run(m, 0.5)
    assert m.m2_powered and not di(m, "m2_run_fb")


def test_rejects_fill_the_bin_and_a_removed_bin_is_emptied(m):
    for _ in range(2):
        m.add_item(380.0, x=m.p.pusher_center)
        set_out(m, div_extend=True)
        run(m, 0.4)
        set_out(m, div_extend=False)
        run(m, 0.4)
    assert m.bin_count == 2 and di(m, "bin_in_place")
    m.panel.bin_removed = True
    run(m, 0.01)
    assert m.bin_count == 0 and not di(m, "bin_in_place")
