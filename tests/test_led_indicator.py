"""Tests for the status LED indicator (simulate mode — no GPIO)."""
from __future__ import annotations

import time

from led_indicator.config import LedConfig
from led_indicator.indicator import LedIndicator, LedState, _BLINK, _COLOR


def _cfg() -> LedConfig:
    return LedConfig(base_url="http://localhost:8000", led_gpio=27,
                     ring_seconds=5.0, mode="simulate")


def test_ws_url():
    assert _cfg().ws_url == "ws://localhost:8000/ws/bell-monitor"


def test_starts_idle_and_simulate_has_no_hardware():
    led = LedIndicator(_cfg())
    assert led.state == LedState.IDLE
    assert led._real is False


def test_set_state_transitions():
    led = LedIndicator(_cfg())
    led.set_state(LedState.RINGING)
    assert led.state == LedState.RINGING
    led.set_state(LedState.EMERGENCY)
    assert led.state == LedState.EMERGENCY


def test_blink_profiles_defined_for_active_states():
    assert LedState.RINGING in _BLINK
    assert LedState.EMERGENCY in _BLINK
    # emergency blinks faster than a normal ring
    assert _BLINK[LedState.EMERGENCY][0] < _BLINK[LedState.RINGING][0]


def test_start_run_stop_cycle_no_error():
    led = LedIndicator(_cfg())
    led.start()
    led.set_state(LedState.EMERGENCY)
    time.sleep(0.2)
    led.set_state(LedState.IDLE)
    led.stop()                 # must join cleanly without raising
    assert led._stop.is_set()


def _rgb_cfg() -> LedConfig:
    return LedConfig(base_url="http://localhost:8000", led_gpio=27,
                     ring_seconds=5.0, mode="simulate")


def test_rgb_is_default_with_exact_pins():
    # RGB is the default; exact pins are R=27, G=22, B=23.
    c = _rgb_cfg()
    assert c.rgb is True
    assert (c.gpio_r, c.gpio_g, c.gpio_b) == (27, 22, 23)


def test_color_map_is_green_blue_red():
    # Distinct colours per state: idle green, ringing blue, emergency red.
    assert _COLOR[LedState.IDLE] == (0.0, 1.0, 0.0)
    assert _COLOR[LedState.RINGING] == (0.0, 0.0, 1.0)
    assert _COLOR[LedState.EMERGENCY] == (1.0, 0.0, 0.0)


def test_rgb_simulate_has_no_hardware():
    led = LedIndicator(_rgb_cfg())
    assert led._real is False
    assert led._rgb is None and led._led is None



def test_active_high_defaults_true_common_cathode():
    assert _rgb_cfg().active_high is True


def test_common_anode_config_accepted():
    c = LedConfig(base_url="http://localhost:8000", led_gpio=27, ring_seconds=5.0, mode="simulate", active_high=False)
    assert c.active_high is False
    led = LedIndicator(c)
    assert led._real is False

