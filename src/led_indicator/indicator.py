"""Status LED driver (RGB or mono).
Reflects the bell state on a common-cathode RGB GPIO LED:
 * IDLE - green, slow heartbeat pulse (system OK / online idle)
 * RINGING - blue, steady blink (a normal bell is ringing)
 * EMERGENCY - red, fast blink (CONTINUOUS pattern / panic active)
A background thread drives the LED from the current state. On the Pi it uses
gpiozero (lgpio backend): RGBLED when cfg.rgb, else a single PWMLED. In simulate
mode it just logs state transitions, so it runs on any machine.
"""
from __future__ import annotations
import logging
import threading
import time
from enum import Enum
from .config import LedConfig
log = logging.getLogger("led_indicator")
class LedState(str, Enum):
    IDLE = "idle"
    RINGING = "ringing"
    EMERGENCY = "emergency"
_BLINK = {
    LedState.RINGING: (0.25, 0.25),
    LedState.EMERGENCY: (0.08, 0.08),
}
_COLOR = {
    LedState.IDLE: (0.0, 1.0, 0.0),
    LedState.RINGING: (0.0, 0.0, 1.0),
    LedState.EMERGENCY: (1.0, 0.0, 0.0),
}
class LedIndicator:
    def __init__(self, cfg: LedConfig):
        self.cfg = cfg
        self.state = LedState.IDLE
        self._led = None
        self._rgb = None
        self._real = False
        self._stop = threading.Event()
        self._thread = None
        if cfg.mode != "simulate":
            try:
                if cfg.rgb:
                    from gpiozero import RGBLED
                    self._rgb = RGBLED(cfg.gpio_r, cfg.gpio_g, cfg.gpio_b, active_high=cfg.active_high)
                else:
                    from gpiozero import PWMLED
                    self._led = PWMLED(cfg.led_gpio)
                self._real = True
            except Exception as exc: # noqa: BLE001
                log.warning("GPIO unavailable (%s) - simulate mode", exc)
        log.info("LED init: mode=%s real=%s rgb=%s pins=(r%s,g%s,b%s) active_high=%s", cfg.mode, self._real, cfg.rgb, cfg.gpio_r, cfg.gpio_g, cfg.gpio_b, cfg.active_high)
    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop, name="led", daemon=True)
        self._thread.start()
    def set_state(self, state: LedState) -> None:
        if state != self.state:
            log.info("LED -> %s", state.value)
            self.state = state

    def solid(self, r, g, b):
        """Drive a static RGB colour immediately (diagnostic; bypasses the state loop)."""
        if not self._real:
            log.info("LED solid (simulate) -> (%s, %s, %s)", r, g, b)
            return
        try:
            if self._rgb is not None:
                self._rgb.color = (r, g, b)
            elif self._led is not None:
                self._led.value = max(r, g, b)
        except Exception: # noqa: BLE001
            pass
    def _set_brightness(self, value: float) -> None:
        if not self._real:
            return
        try:
            if self._rgb is not None:
                r, g, b = _COLOR[self.state]
                self._rgb.color = (r * value, g * value, b * value)
            elif self._led is not None:
                self._led.value = value
        except Exception: # noqa: BLE001
            pass
    def _loop(self) -> None:
        t = 0.0
        while not self._stop.is_set():
            st = self.state
            if st == LedState.IDLE:
                t = (t + 0.05) % 2.0
                self._set_brightness(0.2 + 0.8 * (1 - abs(1 - t)))
                if not self._real:
                    self._stop.wait(2.0)
                else:
                    time.sleep(0.05)
            else:
                on, off = _BLINK[st]
                self._set_brightness(1.0)
                if self._stop.wait(on): break
                self._set_brightness(0.0)
                if self._stop.wait(off): break
    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)
        self._set_brightness(0.0)

