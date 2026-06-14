"""Real load-cell sensor read through an HX711 amplifier on a Raspberry Pi.

This is the swap-in point for real hardware. The GPIO libraries are imported
lazily so the rest of the project runs anywhere (CI, a laptop) without them.
On a non-Pi machine, constructing this raises a clear, actionable error.
"""

from __future__ import annotations

from ..models import HX711SensorConfig
from .base import WeightSensor

_INSTALL_HINT = (
    "HX711 support requires the 'hx711' and 'RPi.GPIO' packages on a Raspberry Pi. "
    "Install them with: pip install -r requirements-hardware.txt (run on the Pi)."
)


class HX711Sensor(WeightSensor):
    def __init__(self, config: HX711SensorConfig) -> None:
        try:
            from hx711 import HX711  # type: ignore
        except ImportError as exc:  # pragma: no cover - exercised only off-Pi
            raise RuntimeError(_INSTALL_HINT) from exc

        self._cfg = config
        self._hx = HX711(dout_pin=config.dout_pin, pd_sck_pin=config.sck_pin)

    def read_grams(self) -> float:
        raw = self._hx.get_raw_data_mean(readings=self._cfg.readings_to_average)
        if raw is None or raw is False:
            raise RuntimeError("HX711 returned no data (check wiring/power)")
        return (raw - self._cfg.offset) / self._cfg.reference_unit

    def close(self) -> None:  # pragma: no cover - hardware only
        try:
            import RPi.GPIO as GPIO  # type: ignore

            GPIO.cleanup()
        except Exception:
            pass
