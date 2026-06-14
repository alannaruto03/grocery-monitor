"""The polling loop: read each sensor, store, compute status, evaluate alerts.

Runs as an asyncio task alongside the FastAPI web server. Keeps an in-memory
cache of the latest status per slot so the dashboard's live view is instant and
doesn't query the DB on every request.
"""

from __future__ import annotations

import asyncio
import logging

from . import conversion
from .alerts import AlertEngine
from .db import Database, utcnow_iso
from .models import AppConfig, Reading, SlotConfig, SlotStatus
from .sensors import WeightSensor, build_sensor

logger = logging.getLogger(__name__)

# Prune at most this often (in poll cycles) to avoid deleting every tick.
_PRUNE_EVERY_CYCLES = 720


class Poller:
    def __init__(self, config: AppConfig, db: Database) -> None:
        self._config = config
        self._db = db
        self._slots: dict[str, SlotConfig] = {s.id: s for s in config.slots}
        self._sensors: dict[str, WeightSensor] = {
            s.id: build_sensor(s) for s in config.slots
        }
        self._alerts = AlertEngine(config.alerts, db)
        self._latest: dict[str, SlotStatus] = {}
        self._task: asyncio.Task | None = None
        self._cycle = 0
        self.last_poll_ts: str | None = None

    @property
    def latest(self) -> dict[str, SlotStatus]:
        return self._latest

    def poll_once(self) -> list[SlotStatus]:
        """Read every sensor once, persist, update cache, and evaluate alerts."""
        statuses: list[SlotStatus] = []
        ts = utcnow_iso()
        for slot_id, slot in self._slots.items():
            try:
                gross = self._sensors[slot_id].read_grams()
            except Exception:
                logger.exception("sensor read failed for slot %s; skipping", slot_id)
                continue

            net = conversion.net_grams(gross, slot.empty_grams)
            pct = conversion.percent_remaining(
                gross, slot.empty_grams, slot.full_grams
            )
            qty = conversion.estimated_quantity(
                gross, slot.empty_grams, slot.full_grams, slot.full_quantity
            )

            self._db.insert_reading(
                Reading(
                    slot_id=slot_id, ts=ts, gross_grams=gross,
                    net_grams=net, percent=pct,
                )
            )

            status = SlotStatus(
                id=slot.id,
                name=slot.name,
                unit=slot.unit,
                percent=pct,
                net_grams=net,
                gross_grams=gross,
                estimated_quantity=qty,
                low_threshold_pct=slot.low_threshold_pct,
                below_threshold=conversion.is_below_threshold(
                    pct, slot.low_threshold_pct
                ),
                last_ts=ts,
            )
            self._latest[slot_id] = status
            statuses.append(status)

        self.last_poll_ts = ts
        self._alerts.evaluate(statuses)

        self._cycle += 1
        if self._cycle % _PRUNE_EVERY_CYCLES == 0:
            deleted = self._db.prune_old_readings(
                self._config.database.history_retention_days
            )
            if deleted:
                logger.info("pruned %d old readings", deleted)

        return statuses

    async def run(self) -> None:
        interval = self._config.polling.interval_seconds
        logger.info("poller started: %d slots, %.1fs interval", len(self._slots), interval)
        while True:
            try:
                self.poll_once()
            except Exception:
                logger.exception("poll cycle failed")
            await asyncio.sleep(interval)

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self.run())

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        for sensor in self._sensors.values():
            sensor.close()
