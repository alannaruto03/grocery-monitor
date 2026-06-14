import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

# Make the project root importable when running `pytest` from anywhere.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from grocery_monitor.db import Database  # noqa: E402
from grocery_monitor.models import AppConfig  # noqa: E402


@pytest.fixture
def sample_config_dict():
    return {
        "database": {"path": ":memory:", "history_retention_days": 30},
        "polling": {"interval_seconds": 1},
        "alerts": {
            "enabled": True,
            "dry_run": True,
            "cooldown_minutes": 60,
            "recovery_hysteresis_pct": 5,
        },
        "web": {"host": "127.0.0.1", "port": 8000},
        "slots": [
            {
                "id": "coffee",
                "name": "Coffee Beans",
                "unit": "cups",
                "empty_grams": 250.0,
                "full_grams": 1250.0,
                "full_quantity": 80,
                "low_threshold_pct": 20,
                "sensor": {"type": "simulated", "deplete_grams_per_hour": 40, "seed": 1},
            },
            {
                "id": "rice",
                "name": "White Rice",
                "unit": "g",
                "empty_grams": 180.0,
                "full_grams": 2180.0,
                "low_threshold_pct": 15,
                "sensor": {"type": "simulated", "deplete_grams_per_hour": 120, "seed": 2},
            },
        ],
    }


@pytest.fixture
def sample_config(sample_config_dict):
    return AppConfig.model_validate(sample_config_dict)


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "test.db")
    yield database
    database.close()


class FakeClock:
    """A controllable UTC clock for deterministic time-based tests."""

    def __init__(self, start: datetime | None = None):
        self.now = start or datetime(2026, 1, 1, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs) -> None:
        self.now += timedelta(**kwargs)


@pytest.fixture
def clock():
    return FakeClock()
