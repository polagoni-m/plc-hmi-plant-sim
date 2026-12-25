"""Measure the running stack: PLC scan cycle, I/O round trip, HMI command
latency, input-to-output reaction times, speed-loop step response.

    docker compose run --rm bench            # inside the compose network
    python -m bench.measure --out results    # from the host (published ports)

Writes results/benchmark.json (all numbers), raw CSVs, PNG plots and
results/BENCHMARK.md (a table generated from benchmark.json).
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import platform
import statistics
import time
from pathlib import Path

import httpx

from cell import tags
from cell.plcclient import PlcClient

PLC_HOST = os.environ.get("PLC_HOST", "127.0.0.1")
PLC_PORT = int(os.environ.get("PLC_PORT", "5020"))
PLANT_API = os.environ.get("PLANT_API", "http://127.0.0.1:8001")
OPENPLC_COMMIT = "b5d41356dab4aeadca0dd7ca64ba542f870b595d"


def pct(data: list[float], p: float) -> float:
    s = sorted(data)
    if not s:
        return float("nan")
    k = (len(s) - 1) * p / 100.0
    lo, hi = math.floor(k), math.ceil(k)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def stats(data: list[float]) -> dict[str, float]:
    d = [x for x in data if not math.isnan(x)]
    if not d:
        raise SystemExit("no samples recorded")
    return {
        "n": len(d),
        "mean": round(statistics.mean(d), 3),
        "p50": round(pct(d, 50), 3),
        "p95": round(pct(d, 95), 3),
        "p99": round(pct(d, 99), 3),
        "max": round(max(d), 3),
        "min": round(min(d), 3),
        "lost": len(data) - len(d),
    }


class Rig:
    def __init__(self) -> None:
        self.plc = PlcClient(PLC_HOST, PLC_PORT)
        if not self.plc.connect(wait_s=30):
            raise SystemExit(f"PLC not reachable at {PLC_HOST}:{PLC_PORT}")
        self.plant = httpx.Client(base_url=PLANT_API, timeout=120.0)

    def post(self, path: str, body: dict | None = None):
        r = self.plant.post(path, json=body)
        r.raise_for_status()
        return r.json()

    def normalize(self) -> None:
        # stop before resetting the plant, a running line would feed a new item
        self.plc.command("stop")
        self.post("/items/queue", {"weights": [], "exclusive": True})
        self.post("/faults/clear")
        self.post("/panel", {"estop_pressed": False, "guard_open": False, "stop_pressed": False})
        time.sleep(0.1)
        self.post("/reset")
        self.post("/items/queue", {"weights": [], "exclusive": True})
        self.plc.set_bin_capacity(500)  # large reject bin: a full bin would cycle-stop the line
        self.plc.command("reset_counters")
        for _ in range(40):
            self.plc.command("reset")
            self.plc.command("ack_all")
            t = self.plc.tags()
            if t["step"] == 0 and t["alarm_active_word"] == 0:
                break
            time.sleep(0.25)
        else:
            raise SystemExit(f"cell not healthy: {self.plc.tags()['alarms']}")
        self.plc.set_speed_sp(500)
        self.plc.set_weight_window(450, 550)
        self.plc.command("auto")
        self.plc.command("reset_counters")

    def start_auto(self) -> None:
        self.post("/items/queue", {"weights": [], "exclusive": False})  # random product mix
        self.plc.command("start")
        deadline = time.monotonic() + 10
        while self.plc.tags()["step"] not in (30, 32, 40, 50, 60):
            if time.monotonic() > deadline:
                raise SystemExit("cell did not start")
            time.sleep(0.05)


# --------------------------------------------------------------- 1. scan
def measure_scan(rig: Rig, seconds: float, out: Path) -> dict:
    rig.plc.command("reset_stats")
    rows = []
    t_end = time.monotonic() + seconds
    c0 = rig.plc.tags()["counts"]["total"]
    t_items0 = time.monotonic()
    while time.monotonic() < t_end:
        regs = rig.plc.read_mw(tags.MW_SCAN_COUNT, 5)
        rows.append((time.monotonic(), *regs))
        time.sleep(0.002)
    c1 = rig.plc.tags()["counts"]["total"]
    t_items1 = time.monotonic()
    with open(out / "scan_samples.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t_s", "scan_count", "exec_last_us", "exec_max_us", "lat_last_us", "lat_max_us"])
        for r in rows:
            w.writerow([round(r[0] - rows[0][0], 6), *r[1:]])
    # scan counter is a UINT that wraps at 65536
    scans = 0
    for a, b in zip(rows, rows[1:]):
        scans += (b[1] - a[1]) % 65536
    span = rows[-1][0] - rows[0][0]
    exec_s = [float(r[2]) for r in rows]
    lat_s = [float(r[4]) for r in rows]
    return {
        "window_s": round(span, 2),
        "samples": len(rows),
        "scans_counted": scans,
        "task_interval_ms": 10.0,
        "mean_scan_period_ms": round(span / scans * 1000.0, 4),
        "exec_time_us_sampled": stats(exec_s),
        "exec_time_us_max_all_scans": rows[-1][3],
        "wakeup_latency_us_sampled": stats(lat_s),
        "wakeup_latency_us_max_all_scans": rows[-1][5],
        "items_sorted": c1 - c0,
        "throughput_items_per_min": round((c1 - c0) / (t_items1 - t_items0) * 60.0, 1),
    }


# --------------------------------------------------------- 2. loopback
def measure_loopback(rig: Rig, n: int, out: Path) -> dict:
    samples = rig.post("/bench/loopback", {"n": n, "gap_ms_max": 20.0})["samples_ms"]
    with open(out / "io_loopback_ms.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["sample", "round_trip_ms"])
        for i, s in enumerate(samples):
            w.writerow([i, s])
    return {"io_round_trip_ms": stats([float(s) for s in samples]), "samples": samples}


# ------------------------------------------------------- 3. HMI command
def measure_hmi(rig: Rig, n: int) -> dict:
    ms = []
    for _ in range(n):
        ms.append(rig.plc.command("ack_all"))
        time.sleep(0.005)
    return {"hmi_command_consumed_ms": stats(ms)}


# ----------------------------------------------------- 4. reactions
def measure_estop_reaction(rig: Rig, n: int) -> None:
    """Jog the belt in manual mode, hit the E-stop, record E-stop input ->
    run output off at the remote I/O node (the hardwired circuit has
    already removed power; this is the PLC's own reaction)."""
    rig.plc.command("manual")
    for _ in range(n):
        end = time.monotonic() + 0.6
        while time.monotonic() < end:
            rig.plc.jog(True)
            time.sleep(0.1)
        rig.post("/panel", {"estop_pressed": True})
        time.sleep(0.4)
        rig.post("/panel", {"estop_pressed": False})
        time.sleep(0.1)
        rig.plc.command("reset")
        rig.plc.command("ack_all")
        time.sleep(0.1)
    rig.plc.command("auto")


# ------------------------------------------------------- 5. step response
def measure_speed_step(rig: Rig, sp0: int, sp1: int, out: Path) -> dict:
    rig.plc.set_speed_sp(sp0)
    time.sleep(5.0)
    rows = []
    t0 = time.monotonic()
    rig.plc.set_speed_sp(sp1)
    while time.monotonic() - t0 < 5.0:
        t = rig.plc.tags()
        rows.append((time.monotonic() - t0, t["speed_mm_s"], t["speed_ref_pct"]))
        time.sleep(0.01)
    with open(out / "speed_step.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t_s", "speed_mm_s", "speed_ref_pct"])
        w.writerows([(round(a, 4), b, c) for a, b, c in rows])
    step = sp1 - sp0
    rise10 = next(r[0] for r in rows if r[1] >= sp0 + 0.1 * step)
    rise90 = next(r[0] for r in rows if r[1] >= sp0 + 0.9 * step)
    peak = max(r[1] for r in rows)
    band = 0.02 * sp1
    settle = 0.0
    for r in rows:
        if abs(r[1] - sp1) > band:
            settle = r[0]
    tail = [r[1] for r in rows if r[0] > 4.0]
    return {
        "sp_from_mm_s": sp0,
        "sp_to_mm_s": sp1,
        "rise_time_10_90_s": round(rise90 - rise10, 3),
        "overshoot_pct": round(max(0.0, (peak - sp1) / step * 100.0), 2),
        "settling_time_2pct_s": round(settle, 3),
        "steady_state_error_mm_s": round(statistics.mean(tail) - sp1, 2),
        "rows": rows,
    }


# ----------------------------------------------------------------- plots
def plots(out: Path, res: dict, scan_csv: Path) -> list[str]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    made = []
    lb = [x for x in res["loopback"]["samples"] if not math.isnan(x)]
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    ax.hist(lb, bins=40, color="#4a6fa5")
    s = res["loopback"]["io_round_trip_ms"]
    for k, ls in (("p50", "-"), ("p99", "--")):
        ax.axvline(s[k], color="k", ls=ls, lw=1, label=f"{k} = {s[k]:.1f} ms")
    ax.set_xlabel("round trip, ms (plant input -> PLC scan -> plant output)")
    ax.set_ylabel("samples")
    ax.set_title(f"Remote I/O round trip, n = {s['n']}")
    ax.legend()
    fig.tight_layout()
    fig.savefig(out / "io_round_trip_hist.png", dpi=110)
    made.append("io_round_trip_hist.png")
    plt.close(fig)

    rows = list(csv.DictReader(open(scan_csv)))
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    ax.plot([float(r["t_s"]) for r in rows], [int(r["exec_last_us"]) for r in rows], ".", ms=2, label="scan execution time")
    ax.plot([float(r["t_s"]) for r in rows], [int(r["lat_last_us"]) for r in rows], ".", ms=2, label="task wake-up latency")
    ax.set_xlabel("time, s")
    ax.set_ylabel("us (sampled)")
    ax.set_yscale("log")
    ax.set_title("OpenPLC scan diagnostics while sorting (10 ms task)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(out / "scan_cycle.png", dpi=110)
    made.append("scan_cycle.png")
    plt.close(fig)

    st = res["speed_step"]
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    ax.plot([r[0] for r in st["rows"]], [r[1] for r in st["rows"]], label="belt speed PV (tacho), mm/s")
    ax.axhline(st["sp_to_mm_s"], color="k", ls="--", lw=1, label="setpoint")
    ax2 = ax.twinx()
    ax2.plot([r[0] for r in st["rows"]], [r[2] for r in st["rows"]], color="#c0504d", lw=1, label="drive reference, %")
    ax2.set_ylabel("drive reference, %")
    ax.set_xlabel("time after setpoint step, s")
    ax.set_ylabel("mm/s")
    ax.set_title(f"Belt speed PI loop: {st['sp_from_mm_s']} -> {st['sp_to_mm_s']} mm/s")
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="lower right")
    fig.tight_layout()
    fig.savefig(out / "speed_step.png", dpi=110)
    made.append("speed_step.png")
    plt.close(fig)
    return made


def write_md(out: Path, res: dict) -> None:
    sc, lb, hm, ev, st = res["scan"], res["loopback"]["io_round_trip_ms"], res["hmi"]["hmi_command_consumed_ms"], res["events"], res["speed_step"]
    lines = [
        "# Benchmark results",
        "",
        f"Generated by `bench/measure.py` on {res['env']['date']} ({res['env']['host']}).",
        "All numbers come from `benchmark.json` in this folder. Soft PLC in Docker on a",
        "desktop OS: these are not hard real-time figures.",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| PLC task interval (configured) | {sc['task_interval_ms']} ms |",
        f"| Mean scan period (scan counter over {sc['window_s']} s) | {sc['mean_scan_period_ms']} ms |",
        f"| Scan execution time, sampled p50 / p99 | {sc['exec_time_us_sampled']['p50']} / {sc['exec_time_us_sampled']['p99']} us |",
        f"| Scan execution time, max over all scans | {sc['exec_time_us_max_all_scans']} us |",
        f"| Task wake-up latency, sampled p50 / p99 | {sc['wakeup_latency_us_sampled']['p50']} / {sc['wakeup_latency_us_sampled']['p99']} us |",
        f"| Task wake-up latency, max over all scans | {sc['wakeup_latency_us_max_all_scans']} us |",
        f"| Remote I/O round trip (n={lb['n']}) p50 / p95 / p99 / max | {lb['p50']} / {lb['p95']} / {lb['p99']} / {lb['max']} ms |",
        f"| PE_DIVERT input -> pusher output (n={ev['pe_divert_to_extend_ms']['n']}) p50 / max | {ev['pe_divert_to_extend_ms']['p50']} / {ev['pe_divert_to_extend_ms']['max']} ms |",
        f"| E-stop input -> run output off, while jogging in manual mode (n={ev['estop_to_motor_off_ms']['n']}) p50 / max | {ev['estop_to_motor_off_ms']['p50']} / {ev['estop_to_motor_off_ms']['max']} ms |",
        f"| HMI command write -> consumed by PLC (n={hm['n']}) p50 / p99 | {hm['p50']} / {hm['p99']} ms |",
        f"| Speed step {st['sp_from_mm_s']} -> {st['sp_to_mm_s']} mm/s: rise 10-90 % | {st['rise_time_10_90_s']} s |",
        f"| Speed step: overshoot / settling (2 %) | {st['overshoot_pct']} % / {st['settling_time_2pct_s']} s |",
        f"| Speed step: steady-state error | {st['steady_state_error_mm_s']} mm/s |",
        f"| Throughput at 500 mm/s, single-item tracking | {sc['throughput_items_per_min']} items/min ({sc['items_sorted']} items) |",
        "",
        f"Remote I/O polling period: {res['env']['io_poll_ms']} ms. OpenPLC v3 commit `{OPENPLC_COMMIT[:12]}`.",
        "",
        "![I/O round trip](io_round_trip_hist.png)",
        "![scan cycle](scan_cycle.png)",
        "![speed step](speed_step.png)",
        "",
    ]
    (out / "BENCHMARK.md").write_text("\n".join(lines))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="results")
    ap.add_argument("--scan-seconds", type=float, default=60.0)
    ap.add_argument("--loopback-n", type=int, default=500)
    ap.add_argument("--hmi-n", type=int, default=200)
    ap.add_argument("--estop-n", type=int, default=20)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    rig = Rig()
    res: dict = {
        "env": {
            "date": time.strftime("%Y-%m-%d %H:%M:%S %z"),
            "host": f"{platform.system()} {platform.release()} {platform.machine()}",
            "cpu_count": os.cpu_count(),
            "python": platform.python_version(),
            "openplc_commit": OPENPLC_COMMIT,
            "io_poll_ms": int(os.environ.get("IO_POLL_MS", "10")),
        }
    }
    print("normalizing cell ...", flush=True)
    rig.normalize()
    rig.post("/reset")
    print("1/5 scan cycle and throughput while sorting ...", flush=True)
    rig.start_auto()
    res["scan"] = measure_scan(rig, args.scan_seconds, out)
    print("2/5 speed step response ...", flush=True)
    res["speed_step"] = measure_speed_step(rig, 400, 700, out)
    rig.plc.set_speed_sp(500)
    print("3/5 I/O loopback ...", flush=True)
    res["loopback"] = measure_loopback(rig, args.loopback_n, out)
    rig.plc.command("stop")
    # plant-side probes recorded while sorting (a plant reset clears them)
    ev = {"pe_divert_to_extend_ms": rig.plant.get("/bench/events").json()["pe_divert_to_extend_ms"]}
    print("4/5 HMI command latency ...", flush=True)
    res["hmi"] = measure_hmi(rig, args.hmi_n)
    print("5/5 E-stop reaction ...", flush=True)
    rig.normalize()
    measure_estop_reaction(rig, args.estop_n)
    ev["estop_to_motor_off_ms"] = rig.plant.get("/bench/events").json()["estop_to_motor_off_ms"]
    res["events"] = {k: stats(v) for k, v in ev.items()}
    res["events_raw_ms"] = ev
    rig.normalize()

    res["plots"] = plots(out, res, out / "scan_samples.csv")
    (out / "benchmark.json").write_text(json.dumps(res, indent=1))
    write_md(out, res)
    print((out / "BENCHMARK.md").read_text())


if __name__ == "__main__":
    main()
