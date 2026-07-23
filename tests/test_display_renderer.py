"""Tests for the SPI display client (pure-PIL renderer + simulator backend)."""
from __future__ import annotations

from PIL import Image

from smartbell_display.model import DisplayState
from smartbell_display.renderer import Renderer
from smartbell_display.backends import SimulatorBackend, make_backend
from smartbell_display.config import Config


_PAYLOAD = {
    "class": "Form 1A", "date": "2026-06-19", "day": "Friday",
    "time_now": "09:42:13", "is_school_day": True,
    "current_period": {"label": "Period 3", "type": "lesson",
                       "period_number": 3, "ends_at": "10:20"},
    "next_event": {"label": "Break", "type": "break", "starts_at": "10:20"},
    "minutes_remaining": 12,
    "periods": [
        {"period": 3, "type": "lesson", "subject": "Mathematics",
         "teacher": "Mr. Mushi", "start": "09:40", "end": "10:20",
         "status": "postponed", "reason": "Teacher late"},
    ],
}


def test_state_resolves_current_subject_from_periods():
    st = DisplayState.from_json(_PAYLOAD)
    assert st.in_session is True
    assert st.current_subject == "Mathematics"
    assert st.current_teacher == "Mr. Mushi"
    assert st.current_status == "postponed"


def test_render_normal_state_returns_correct_size_image():
    img = Renderer(320, 240).render(DisplayState.from_json(_PAYLOAD))
    assert isinstance(img, Image.Image)
    assert img.size == (320, 240)


def test_render_alarm_state_returns_image():
    st = DisplayState.from_json(_PAYLOAD)
    st.alarm = True
    st.alarm_message = "Fire drill — evacuate"
    img = Renderer(320, 240).render(st)
    assert img.size == (320, 240)


def test_render_offline_error_state():
    st = DisplayState(class_name="Form 1A", error="Backend unreachable")
    img = Renderer(320, 240).render(st)
    assert img.size == (320, 240)


def test_weekend_state_has_message_and_not_in_session():
    st = DisplayState.from_json({"class": "Form 1A", "is_school_day": False, "periods": []})
    assert st.in_session is False
    assert st.message  # a non-empty idle/off-hours message


def test_simulator_backend_writes_png(tmp_path):
    out = tmp_path / "frame.png"
    cfg = Config(class_name="Form 1A", base_url="http://localhost:8000",
                 backend="simulate", rotation=90, width=320, height=240,
                 spi_port=0, spi_device=0, gpio_dc=24, gpio_rst=25,
                 spi_hz=24_000_000, poll_seconds=30, sim_out=str(out))
    backend = make_backend(cfg)
    assert isinstance(backend, SimulatorBackend)
    backend.show(Renderer(320, 240).render(DisplayState.from_json(_PAYLOAD)))
    assert out.exists() and out.stat().st_size > 0


def _cfg(backend):
    return Config(class_name="Form 1A", base_url="http://localhost:8000",
                  backend=backend, rotation=90, width=320, height=240,
                  spi_port=0, spi_device=0, gpio_dc=24, gpio_rst=25,
                  spi_hz=24_000_000, poll_seconds=30, sim_out="frames/frame.png")


def test_auto_backend_falls_back_to_simulator_without_hardware():
    # Off the Pi there is no `board` module → 'auto' must fall back to the
    # simulator (never raise), so the same config runs on a laptop and the Pi.
    backend = make_backend(_cfg("auto"))
    assert isinstance(backend, SimulatorBackend)


def test_simulate_backend_explicit():
    assert isinstance(make_backend(_cfg("simulate")), SimulatorBackend)
