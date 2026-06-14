"""Pure functions converting a raw gross weight into useful quantities.

Kept side-effect free so they can be unit-tested exhaustively and reused
regardless of whether the reading came from a simulated or a real sensor.
"""

from __future__ import annotations


def net_grams(gross: float, empty_grams: float) -> float:
    """Contents weight = gross reading minus the empty container, never below 0."""
    return max(0.0, gross - empty_grams)


def percent_remaining(gross: float, empty_grams: float, full_grams: float) -> float:
    """Fraction of capacity remaining, clamped to [0, 100].

    Linear interpolation between the empty (tare) weight and the full weight.
    """
    span = full_grams - empty_grams
    if span <= 0:
        return 0.0
    pct = 100.0 * (gross - empty_grams) / span
    return max(0.0, min(100.0, pct))


def estimated_quantity(
    gross: float,
    empty_grams: float,
    full_grams: float,
    full_quantity: float | None,
) -> float | None:
    """Scale percent-remaining into the slot's quantity unit, if one is known."""
    if full_quantity is None:
        return None
    return (percent_remaining(gross, empty_grams, full_grams) / 100.0) * full_quantity


def is_below_threshold(percent: float, low_threshold_pct: float) -> bool:
    return percent < low_threshold_pct
