import pytest

from grocery_monitor.models import HX711SensorConfig, SimulatedSensorConfig, SlotConfig
from grocery_monitor.sensors import SimulatedSensor, build_sensor


class FakeTime:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def advance(self, seconds):
        self.t += seconds


def make_slot(sensor: dict, **overrides) -> SlotConfig:
    base = dict(
        id="x", name="X", empty_grams=250.0, full_grams=1250.0,
        low_threshold_pct=20, sensor=sensor,
    )
    base.update(overrides)
    return SlotConfig.model_validate(base)


def test_simulated_starts_full_and_depletes():
    clock = FakeTime()
    cfg = SimulatedSensorConfig(deplete_grams_per_hour=100, noise_grams=0, start_fraction=1.0)
    s = SimulatedSensor(cfg, empty_grams=250, full_grams=1250, now_fn=clock)

    assert s.read_grams() == pytest.approx(1250, abs=0.01)
    clock.advance(3600)  # one hour
    assert s.read_grams() == pytest.approx(1150, abs=0.01)


def test_simulated_clamps_at_empty_without_restock():
    clock = FakeTime()
    cfg = SimulatedSensorConfig(deplete_grams_per_hour=10000, noise_grams=0, restock_on_empty=False)
    s = SimulatedSensor(cfg, empty_grams=250, full_grams=1250, now_fn=clock)
    s.read_grams()
    clock.advance(3600)
    assert s.read_grams() == pytest.approx(250, abs=0.01)


def test_simulated_restocks_on_empty():
    clock = FakeTime()
    cfg = SimulatedSensorConfig(deplete_grams_per_hour=10000, noise_grams=0, restock_on_empty=True)
    s = SimulatedSensor(cfg, empty_grams=250, full_grams=1250, now_fn=clock)
    s.read_grams()
    clock.advance(3600)
    assert s.read_grams() == pytest.approx(1250, abs=0.01)


def test_factory_builds_simulated():
    slot = make_slot({"type": "simulated", "deplete_grams_per_hour": 10})
    assert isinstance(build_sensor(slot), SimulatedSensor)


def test_factory_hx711_raises_clear_error_without_libs():
    slot = make_slot(
        {"type": "hx711", "dout_pin": 5, "sck_pin": 6, "reference_unit": 400, "offset": 0}
    )
    with pytest.raises(RuntimeError, match="requirements-hardware"):
        build_sensor(slot)


def test_hx711_config_validates():
    cfg = HX711SensorConfig(type="hx711", dout_pin=5, sck_pin=6, reference_unit=400)
    assert cfg.readings_to_average == 5
