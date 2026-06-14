"""A software-only weight sensor that models a slowly depleting container.

Lets the whole pipeline (polling, storage, charts, alerts) be exercised today
with no hardware. Weight decreases over real elapsed time at a configured rate,
with optional gaussian noise, and can auto-restock so you can watch alerts fire
repeatedly.
"""

from __future__ import annotations

import random
import time

from ..models import SimulatedSensorConfig
from .base import WeightSensor


class SimulatedSensor(WeightSensor):
    def __init__(
        self,
        config: SimulatedSensorConfig,
        *,
        empty_grams: float,
        full_grams: float,
        now_fn=time.monotonic,
    ) -> None:
        self._cfg = config
        self._empty = empty_grams
        self._full = full_grams
        self._now = now_fn
        self._rng = random.Random(config.seed)

        contents_span = full_grams - empty_grams
        self._current = empty_grams + contents_span * config.start_fraction
        self._last_t = self._now()

    def read_grams(self) -> float:
        t = self._now()
        elapsed_hours = max(0.0, (t - self._last_t)) / 3600.0
        self._last_t = t

        # Deplete contents over elapsed time.
        self._current -= self._cfg.deplete_grams_per_hour * elapsed_hours

        if self._current <= self._empty:
            if self._cfg.restock_on_empty:
                self._current = self._full
            else:
                self._current = self._empty

        # Add measurement noise around the true value (does not change state).
        noisy = self._current
        if self._cfg.noise_grams > 0:
            noisy += self._rng.gauss(0.0, self._cfg.noise_grams)

        return max(0.0, noisy)
