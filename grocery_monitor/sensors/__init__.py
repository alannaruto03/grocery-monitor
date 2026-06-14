"""Sensor backends and the factory that builds one from slot config."""

from __future__ import annotations

from ..models import HX711SensorConfig, SimulatedSensorConfig, SlotConfig
from .base import WeightSensor
from .simulated import SimulatedSensor

__all__ = ["WeightSensor", "SimulatedSensor", "build_sensor"]


def build_sensor(slot: SlotConfig) -> WeightSensor:
    """Construct the right WeightSensor for a slot based on its sensor.type.

    Swapping a slot to real hardware is purely a config change — set the slot's
    sensor.type to "hx711" — with no code change here.
    """
    sensor_cfg = slot.sensor

    if isinstance(sensor_cfg, SimulatedSensorConfig):
        return SimulatedSensor(
            sensor_cfg,
            empty_grams=slot.empty_grams,
            full_grams=slot.full_grams,
        )

    if isinstance(sensor_cfg, HX711SensorConfig):
        # Imported lazily so machines without GPIO libs can still import this module.
        from .hx711 import HX711Sensor

        return HX711Sensor(sensor_cfg)

    raise ValueError(f"unknown sensor type for slot '{slot.id}': {sensor_cfg!r}")
