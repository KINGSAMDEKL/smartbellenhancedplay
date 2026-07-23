"""Tests for the I2S bell player (simulate mode — no audio device)."""
from __future__ import annotations

from pathlib import Path

from bell_player.config import BellConfig, DEFAULT_SOUNDS
from bell_player.library import SoundLibrary
from bell_player.player import Player, SimulateBackend, RealBackend, make_backend


def _lib() -> SoundLibrary:
    return SoundLibrary(DEFAULT_SOUNDS)


def _cfg(mode="simulate") -> BellConfig:
    return BellConfig(base_url="http://localhost:8000", sounds_dir=DEFAULT_SOUNDS,
                      mode=mode, volume=1.0)


def test_ws_url_derives_bell_monitor_endpoint():
    assert _cfg().ws_url == "ws://localhost:8000/ws/bell-monitor"


def test_library_maps_all_patterns():
    lib = _lib()
    for pat in ("SINGLE", "DOUBLE", "LONG", "MELODY", "CONTINUOUS"):
        assert lib.spec(pat) is not None, pat


def test_continuous_pattern_loops_others_do_not():
    lib = _lib()
    assert lib.spec("CONTINUOUS").loop is True
    assert lib.spec("SINGLE").loop is False


def test_pattern_is_case_insensitive():
    assert _lib().spec("single").pattern == "SINGLE"


def test_unknown_pattern_resolves_to_none():
    file, spec = _lib().resolve("NOPE")
    assert file is None and spec is None


def test_make_backend_simulate():
    assert isinstance(make_backend("simulate"), SimulateBackend)


def test_make_backend_real_instantiates():
    # RealBackend just probes for player binaries; safe to construct anywhere.
    assert isinstance(make_backend("real"), RealBackend)


def test_player_play_and_stop_simulate_no_error():
    p = Player(_cfg(), _lib())
    assert isinstance(p.backend, SimulateBackend)
    p.play("SINGLE")        # one-shot
    p.stop()                # must not raise


def test_player_continuous_then_stop():
    p = Player(_cfg(), _lib())
    p.play("CONTINUOUS")    # looping pattern
    p.stop()                # stop the loop cleanly
    assert p._thread is None


def test_player_unknown_pattern_is_ignored():
    p = Player(_cfg(), _lib())
    p.play("BOGUS")         # logs a warning, starts no thread
    assert p._thread is None
