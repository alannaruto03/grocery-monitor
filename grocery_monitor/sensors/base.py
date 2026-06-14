"""The weight-sensor interface that every sensor backend implements."""

from __future__ import annotations

from abc import ABC, abstractmethod


class WeightSensor(ABC):
    """One weight channel for a single slot.

    Implementations return the *gross* weight (raw, including the container).
    All tare / calibration math lives in `grocery_monitor.conversion` so it is
    shared and testable independent of the sensor backend.
    """

    @abstractmethod
    def read_grams(self) -> float:
        """Return the current gross weight in grams. Should be fast/non-blocking."""

    def tare(self) -> None:
        """Optionally zero the sensor against the current load. Default no-op."""
        return None

    def close(self) -> None:
        """Optionally release hardware resources (GPIO, SPI). Default no-op."""
        return None
