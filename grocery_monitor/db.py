"""SQLite persistence: schema, slot sync, reading inserts/queries, alert state.

A single connection is used in WAL mode so dashboard read queries don't block
the poller's writes. Timestamps are stored as ISO8601 UTC text (sortable,
human-readable; SQLite has no native datetime type).
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .models import HistoryPoint, Reading, SlotConfig

_SCHEMA = """
CREATE TABLE IF NOT EXISTS slots (
    id                TEXT PRIMARY KEY,
    name              TEXT NOT NULL,
    unit              TEXT,
    empty_grams       REAL NOT NULL,
    full_grams        REAL NOT NULL,
    low_threshold_pct REAL NOT NULL,
    updated_at        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS readings (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    slot_id     TEXT NOT NULL REFERENCES slots(id),
    ts          TEXT NOT NULL,
    gross_grams REAL NOT NULL,
    net_grams   REAL NOT NULL,
    percent     REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_readings_slot_ts ON readings (slot_id, ts);

CREATE TABLE IF NOT EXISTS alert_state (
    slot_id       TEXT PRIMARY KEY REFERENCES slots(id),
    last_alert_ts TEXT,
    last_below    INTEGER NOT NULL DEFAULT 0
);
"""


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.executescript(_SCHEMA)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    # -- slots ------------------------------------------------------------- #
    def sync_slots(self, slots: list[SlotConfig]) -> None:
        """Upsert slot definitions from config so the DB mirrors current calibration."""
        now = utcnow_iso()
        with self.conn:
            for s in slots:
                self.conn.execute(
                    """
                    INSERT INTO slots (id, name, unit, empty_grams, full_grams,
                                       low_threshold_pct, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        name=excluded.name,
                        unit=excluded.unit,
                        empty_grams=excluded.empty_grams,
                        full_grams=excluded.full_grams,
                        low_threshold_pct=excluded.low_threshold_pct,
                        updated_at=excluded.updated_at
                    """,
                    (
                        s.id, s.name, s.unit, s.empty_grams, s.full_grams,
                        s.low_threshold_pct, now,
                    ),
                )
                self.conn.execute(
                    "INSERT OR IGNORE INTO alert_state (slot_id) VALUES (?)", (s.id,)
                )

    # -- readings ---------------------------------------------------------- #
    def insert_reading(self, reading: Reading) -> None:
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO readings (slot_id, ts, gross_grams, net_grams, percent)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    reading.slot_id, reading.ts, reading.gross_grams,
                    reading.net_grams, reading.percent,
                ),
            )

    def history(
        self, slot_id: str, *, hours: float, max_points: int = 500
    ) -> list[HistoryPoint]:
        """Return readings for a slot within the last `hours`, downsampled.

        If more than `max_points` rows exist in the window, every Nth row is
        kept so charts stay light on a phone.
        """
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
        rows = self.conn.execute(
            """
            SELECT ts, percent, net_grams
            FROM readings
            WHERE slot_id = ? AND ts >= ?
            ORDER BY ts ASC
            """,
            (slot_id, cutoff),
        ).fetchall()

        step = max(1, len(rows) // max_points)
        return [
            HistoryPoint(ts=r["ts"], percent=r["percent"], net_grams=r["net_grams"])
            for r in rows[::step]
        ]

    def prune_old_readings(self, retention_days: int) -> int:
        """Delete readings older than retention_days. 0 means keep forever."""
        if retention_days <= 0:
            return 0
        cutoff = (
            datetime.now(timezone.utc) - timedelta(days=retention_days)
        ).isoformat()
        with self.conn:
            cur = self.conn.execute("DELETE FROM readings WHERE ts < ?", (cutoff,))
            return cur.rowcount

    # -- alert state ------------------------------------------------------- #
    def get_alert_state(self, slot_id: str) -> tuple[str | None, bool]:
        row = self.conn.execute(
            "SELECT last_alert_ts, last_below FROM alert_state WHERE slot_id = ?",
            (slot_id,),
        ).fetchone()
        if row is None:
            return None, False
        return row["last_alert_ts"], bool(row["last_below"])

    def set_alert_state(
        self, slot_id: str, *, last_alert_ts: str | None, last_below: bool
    ) -> None:
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO alert_state (slot_id, last_alert_ts, last_below)
                VALUES (?, ?, ?)
                ON CONFLICT(slot_id) DO UPDATE SET
                    last_alert_ts=excluded.last_alert_ts,
                    last_below=excluded.last_below
                """,
                (slot_id, last_alert_ts, int(last_below)),
            )
