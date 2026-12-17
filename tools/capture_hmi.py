"""Record the HMI with a headless browser: one PNG screenshot and a short GIF.

Needs the stack running (docker compose up -d) and, on the host:
    pip install playwright pillow && playwright install --with-deps chromium
    python tools/capture_hmi.py --out docs/img

The script operates the HMI only through the page (button clicks), like an
operator would: start, a few items sorted, E-stop from the simulator panel,
acknowledge, release, reset, restart. A last screenshot shows the reject
take-away interlock: bin pulled, start refused with the missing permissive.
"""

from __future__ import annotations

import argparse
import io
import time
from pathlib import Path

import httpx
from PIL import Image
from playwright.sync_api import sync_playwright

HMI = "http://127.0.0.1:8080"
PLANT = "http://127.0.0.1:8001"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="docs/img")
    ap.add_argument("--width", type=int, default=1360)
    ap.add_argument("--height", type=int, default=900)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    plant = httpx.Client(base_url=PLANT, timeout=10)
    hmi = httpx.Client(base_url=HMI, timeout=10)
    # clean start: plant reset, trips reset, counters zero, a known product mix
    plant.post("/faults/clear")
    plant.post("/reset")
    for c in ("stop", "reset", "ack_all", "auto", "reset_counters"):
        hmi.post(f"/api/cmd/{c}")
    hmi.post("/api/setpoints", json={"speed_sp": 500, "weight_min": 450, "weight_max": 550, "bin_capacity": 40})
    plant.post("/items/queue", json={"weights": [502, 381, 517, 498, 640, 509, 493, 505, 420, 511], "exclusive": False})

    frames: list[Image.Image] = []

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": args.width, "height": args.height})
        page.goto(HMI)
        page.wait_for_selector("#step:not(:empty)")
        time.sleep(1.0)

        def grab(n: int = 1, dt: float = 0.25) -> None:
            for _ in range(n):
                png = page.screenshot()
                im = Image.open(io.BytesIO(png)).convert("RGB")
                im = im.resize((im.width * 2 // 3, im.height * 2 // 3), Image.LANCZOS)
                frames.append(im)
                time.sleep(dt)

        grab(4)
        page.click('button[data-cmd="start"]')
        grab(60)  # prestart horn, purge, first items
        page.screenshot(path=str(out / "hmi_running.png"))
        grab(30)
        page.click("#sim-estop")
        grab(12)
        page.screenshot(path=str(out / "hmi_estop.png"))
        page.click('button[data-ack="ESTOP"]')
        grab(6)
        page.click("#sim-estop")  # pull the E-stop out
        grab(6)
        page.click('button[data-cmd="reset"]')
        grab(4)
        page.click('button[data-cmd="start"]')
        grab(24)
        # reject take-away interlock (ladder program): stop, pull the bin,
        # try to start
        page.click('button[data-cmd="stop"]')
        time.sleep(4.0)  # M2 run-on
        page.click("#sim-bin")
        time.sleep(0.6)
        page.click('button[data-cmd="start"]')
        page.wait_for_selector("#cmd-feedback.nok")
        time.sleep(0.5)
        page.screenshot(path=str(out / "hmi_takeaway_interlock.png"))
        page.click("#sim-bin")
        browser.close()

    gif = out / "hmi_demo.gif"
    pal = [f.quantize(colors=96, method=Image.Quantize.MEDIANCUT) for f in frames]
    pal[0].save(gif, save_all=True, append_images=pal[1:], duration=250, loop=0, optimize=True)
    print(f"{len(frames)} frames -> {gif} ({gif.stat().st_size // 1024} KiB)")


if __name__ == "__main__":
    main()
