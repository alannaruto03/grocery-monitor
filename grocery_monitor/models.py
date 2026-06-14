"""Pydantic schemas for configuration and API payloads.

These models are the single source of truth for the shape of the config file
and the JSON the web API returns. Validation here catches mistakes (bad
thresholds, full < empty, duplicate slot ids, unknown sensor type) at load
time rather than at runtime deep inside the poller.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


# --------------------------------------------------------------------------- #
# Sensor configuration
# --------------------------------------------------------------------------- #
class SimulatedSensorConfig(BaseModel):
    """Parameters for the software-only depleting sensor used in development."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["simulated"] = "simulated"
    deplete_grams_per_hour: float = Field(0.0, ge=0)
    noise_grams: float = Field(0.0, ge=0)
    start_fraction: float = Field(1.0, ge=0, le=1)
    restock_on_empty: bool = False
    seed: int | None = None  # set for deterministic noise in tests


class HX711SensorConfig(BaseModel):
    """Parameters for a real load cell read through an HX711 amplifier."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["hx711"]
    dout_pin: int
    sck_pin: int
    reference_unit: float = Field(..., description="grams per raw count, from calibration")
    offset: float = Field(0.0, description="raw reading at zero load, from calibration")
    readings_to_average: int = Field(5, ge=1)


SensorConfig = Annotated[
    SimulatedSensorConfig | HX711SensorConfig,
    Field(discriminator="type"),
]


# --------------------------------------------------------------------------- #
# Slot configuration
# --------------------------------------------------------------------------- #
class SlotConfig(BaseModel):
    """One monitored item: a container on its own weight channel."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    unit: str | None = None
    empty_grams: float = Field(..., ge=0, description="tare / empty container weight")
    full_grams: float = Field(..., gt=0, description="weight when freshly stocked")
    full_quantity: float | None = Field(
        None, gt=0, description="optional: quantity (in `unit`) when full"
    )
    low_threshold_pct: float = Field(..., ge=0, le=100)
    sensor: SensorConfig

    @model_validator(mode="after")
    def _check_weights(self) -> "SlotConfig":
        if self.full_grams <= self.empty_grams:
            raise ValueError(
                f"slot '{self.id}': full_grams ({self.full_grams}) must be greater "
                f"than empty_grams ({self.empty_grams})"
            )
        return self


# --------------------------------------------------------------------------- #
# Top-level app configuration
# --------------------------------------------------------------------------- #
class DatabaseConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = "grocery.db"
    history_retention_days: int = Field(30, ge=0)


class PollingConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    interval_seconds: float = Field(5.0, gt=0)


class EmailConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    smtp_host: str
    smtp_port: int = 587
    use_starttls: bool = True
    username: str
    from_addr: str
    to_addrs: list[str] = Field(..., min_length=1)
    # Password is injected from the SMTP_PASSWORD env var, never the file.
    password: str | None = Field(default=None, exclude=True)


class AlertsConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool = True
    dry_run: bool = True
    cooldown_minutes: float = Field(360.0, ge=0)
    recovery_hysteresis_pct: float = Field(5.0, ge=0)
    email: EmailConfig | None = None


class WebConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    host: str = "0.0.0.0"
    port: int = 8000


class AppConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    database: DatabaseConfig = Field(default_factory=DatabaseConfig)
    polling: PollingConfig = Field(default_factory=PollingConfig)
    alerts: AlertsConfig = Field(default_factory=AlertsConfig)
    web: WebConfig = Field(default_factory=WebConfig)
    slots: list[SlotConfig] = Field(..., min_length=1)

    @model_validator(mode="after")
    def _unique_slot_ids(self) -> "AppConfig":
        ids = [s.id for s in self.slots]
        dupes = {i for i in ids if ids.count(i) > 1}
        if dupes:
            raise ValueError(f"duplicate slot ids: {sorted(dupes)}")
        return self

    @model_validator(mode="after")
    def _email_required_when_sending(self) -> "AppConfig":
        if self.alerts.enabled and not self.alerts.dry_run and self.alerts.email is None:
            raise ValueError(
                "alerts.email must be configured when alerts are enabled and dry_run is false"
            )
        return self


# --------------------------------------------------------------------------- #
# API / runtime payloads
# --------------------------------------------------------------------------- #
class Reading(BaseModel):
    """A single stored weight sample for a slot."""

    slot_id: str
    ts: str  # ISO8601 UTC
    gross_grams: float
    net_grams: float
    percent: float


class SlotStatus(BaseModel):
    """Latest state of a slot, as shown on the dashboard."""

    id: str
    name: str
    unit: str | None = None
    percent: float
    net_grams: float
    gross_grams: float
    estimated_quantity: float | None = None
    low_threshold_pct: float
    below_threshold: bool
    last_ts: str | None = None


class HistoryPoint(BaseModel):
    ts: str
    percent: float
    net_grams: float


def to_jsonable(model: BaseModel) -> dict[str, Any]:
    """Convenience for endpoints/tests."""
    return model.model_dump()
