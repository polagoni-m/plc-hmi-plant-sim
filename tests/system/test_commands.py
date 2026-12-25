"""HMI commands from two Modbus clients at the same time: a stop is never lost."""

import time

import pytest

from cell import tags
from cell.plcclient import PlcClient

pytestmark = pytest.mark.system


@pytest.fixture
def second_hmi(cell):
    c = PlcClient(cell.plc.client.comm_params.host, cell.plc.client.comm_params.port, timeout=1.0)
    assert c.connect(wait_s=5.0)
    yield c
    c.close()


def test_stop_is_not_lost_when_another_client_writes_a_command(cell, second_hmi):
    """Both writes land within one 10 ms scan in most of the trials."""
    lost = 0
    for _ in range(25):
        cell.cmd("start")
        cell.wait(lambda t: t["step"] == 5, 0.5, "prestart")
        cell.plc.command("stop", wait=False)
        second_hmi.command("ack_all", wait=False)
        time.sleep(0.05)
        if cell.tags()["step"] != 0:
            lost += 1
            cell.cmd("stop")
        cell.wait(lambda t: t["step"] == 0, 0.5, "stopped")
    assert lost == 0, f"{lost} of 25 stop commands lost"


def test_stop_wins_over_start_in_the_same_scan(cell):
    start_and_stop = 1 << tags.CMD_BITS["start"] | 1 << tags.CMD_BITS["stop"]
    cell.plc.write_mw(tags.MW_CMD, start_and_stop)
    cell.hold(lambda t: t["step"] == 0, 0.5, "stopped cell stays stopped")
    cell.cmd("start")
    cell.wait(lambda t: t["step"] == 5, 0.5, "prestart")
    cell.plc.write_mw(tags.MW_CMD, start_and_stop)
    time.sleep(0.05)
    cell.hold(lambda t: t["step"] == 0, 0.5, "running cell stops and does not start again")


def test_stop_bit_in_the_command_word_still_works(cell):
    cell.cmd("start")
    cell.wait(lambda t: t["step"] == 5, 0.5, "prestart")
    cell.plc.write_mw(tags.MW_CMD, 1 << tags.CMD_BITS["stop"])
    cell.wait(lambda t: t["step"] == 0, 0.2, "stopped by %MW0 bit 1")
