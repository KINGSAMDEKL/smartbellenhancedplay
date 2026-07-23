"""Status LED indicator configuration."""
from __future__ import annotations
import os
from dataclasses import dataclass
@dataclass
class LedConfig:
    base_url: str
    led_gpio: int
    ring_seconds: float
    mode: str
    rgb: bool = True
    gpio_r: int = 27
    gpio_g: int = 22
    gpio_b: int = 23
    active_high: bool = True
    @property
    def ws_url(self) -> str:
        base = self.base_url.rstrip("/")
        ws = base.replace("https://", "wss://").replace("http://", "ws://")
        return f"{ws}/ws/bell-monitor"
def load_config() -> LedConfig:
    return LedConfig(
        base_url=os.environ.get("LED_BASE_URL", "http://localhost:8000"),
        led_gpio=int(os.environ.get("LED_GPIO", "27")),
        ring_seconds=float(os.environ.get("LED_RING_SECONDS", "5")),
        mode=os.environ.get("LED_MODE", "auto").lower(),
        rgb=os.environ.get("LED_RGB", "true").lower() in ("1", "true", "yes"),
        gpio_r=int(os.environ.get("LED_GPIO_R", "27")),
        gpio_g=int(os.environ.get("LED_GPIO_G", "22")),
        gpio_b=int(os.environ.get("LED_GPIO_B", "23")),
        active_high=os.environ.get("LED_ACTIVE_HIGH", "true").lower() in ("1", "true", "yes"),
    )

