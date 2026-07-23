"""Status LED entry point + CLI.

Live (on the Pi):   python -m led_indicator
Demo (no hardware): python -m led_indicator --simulate --demo
"""
from __future__ import annotations

import argparse
import json
import logging
import signal
import sys
import threading
import time

from .config import load_config
from .indicator import LedIndicator, LedState


def _args(argv):
    p = argparse.ArgumentParser(prog="led-indicator", description="SmartBell status LED")
    p.add_argument("--base-url", default=None)
    p.add_argument("--gpio", type=int, default=None)
    p.add_argument("--mode", choices=["auto", "real", "simulate"], default=None)
    p.add_argument("--simulate", action="store_true")
    p.add_argument("--demo", action="store_true", help="Cycle IDLE→RINGING→EMERGENCY→IDLE and exit")
    p.add_argument("--verbose", "-v", action="store_true")
    p.add_argument("--test", action="store_true", help="Walk solid RED, GREEN, BLUE, WHITE, OFF (3s each) to check RGB wiring/mapping")
    p.add_argument("--color", nargs=3, type=float, metavar=("R", "G", "B"), default=None, help="Hold a static R G B colour, each 0-1, until Ctrl-C")
    p.add_argument("--active-low", action="store_true", help="Drive channels active-low (for common-anode RGB LEDs)")
    return p.parse_args(argv)


def run(argv=None) -> int:
    a = _args(argv if argv is not None else sys.argv[1:])
    logging.basicConfig(level=logging.DEBUG if a.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_config()
    if a.base_url:
        cfg.base_url = a.base_url
    if a.gpio is not None:
        cfg.led_gpio = a.gpio
    if a.mode:
        cfg.mode = a.mode
    if a.simulate:
        cfg.mode = "simulate"
    if a.active_low:
        cfg.active_high = False

    led = LedIndicator(cfg)
    if a.test:
        for name, r, g, b in (("RED", 1.0, 0.0, 0.0), ("GREEN", 0.0, 1.0, 0.0), ("BLUE", 0.0, 0.0, 1.0), ("WHITE", 1.0, 1.0, 1.0), ("OFF", 0.0, 0.0, 0.0)):
            logging.getLogger("led_indicator").info("TEST colour -> %s (r=%s g=%s b=%s)", name, r, g, b)
            led.solid(r, g, b)
            time.sleep(3)
        led.stop()
        return 0
    if a.color is not None:
        r, g, b = a.color
        logging.getLogger("led_indicator").info("HOLD colour r=%s g=%s b=%s (Ctrl-C to exit)", r, g, b)
        led.solid(r, g, b)
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
        led.stop()
        return 0
    led.start()

    if a.demo:
        for st in (LedState.RINGING, LedState.EMERGENCY, LedState.IDLE):
            led.set_state(st)
            time.sleep(2)
        led.stop()
        return 0

    # Live mode: reflect bell-monitor ring/stop events.
    import websocket  # websocket-client

    revert_timer = {"t": None}

    def on_message(_ws, message):
        try:
            data = json.loads(message)
        except (ValueError, TypeError):
            return
        kind = data.get("type")
        if kind == "ring":
            pat = (data.get("pattern") or "").upper()
            led.set_state(LedState.EMERGENCY if pat == "CONTINUOUS" else LedState.RINGING)
            if pat != "CONTINUOUS":
                # auto-return to idle after a one-shot ring
                if revert_timer["t"]:
                    revert_timer["t"].cancel()
                tmr = threading.Timer(cfg.ring_seconds, lambda: led.set_state(LedState.IDLE))
                tmr.daemon = True
                tmr.start()
                revert_timer["t"] = tmr
        elif kind == "stop":
            led.set_state(LedState.IDLE)

    stop = {"f": False}
    conn = {"ws": None}

    def _shutdown(*_):
        stop["f"] = True
        w = conn["ws"]
        if w is not None:
            try:
                w.close()
            except Exception: # noqa: BLE001
                pass

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    backoff = 1
    while not stop["f"]:
        try:
            ws = websocket.WebSocketApp(cfg.ws_url, on_message=on_message,
                                        on_open=lambda _w: logging.getLogger("led_indicator").info(
                                            "connected to %s", cfg.ws_url))
            conn["ws"] = ws
            ws.run_forever(ping_interval=20, ping_timeout=10)
        except Exception:  # noqa: BLE001
            pass
        if stop["f"]:
            break
        time.sleep(backoff)
        backoff = min(backoff * 2, 30)

    led.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
