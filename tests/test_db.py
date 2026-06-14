from datetime import datetime, timedelta, timezone

from grocery_monitor.models import Reading


def test_sync_slots_and_alert_state(db, sample_config):
    db.sync_slots(sample_config.slots)
    rows = db.conn.execute("SELECT id FROM slots ORDER BY id").fetchall()
    assert [r["id"] for r in rows] == ["coffee", "rice"]
    # alert_state row auto-created per slot
    last_ts, last_below = db.get_alert_state("coffee")
    assert last_ts is None and last_below is False


def test_sync_slots_is_idempotent_upsert(db, sample_config):
    db.sync_slots(sample_config.slots)
    db.sync_slots(sample_config.slots)
    count = db.conn.execute("SELECT COUNT(*) c FROM slots").fetchone()["c"]
    assert count == 2


def test_insert_and_history_ordering(db, sample_config):
    db.sync_slots(sample_config.slots)
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for i in range(3):
        ts = (base + timedelta(minutes=i)).isoformat()
        db.insert_reading(
            Reading(slot_id="coffee", ts=ts, gross_grams=1000 - i, net_grams=750 - i, percent=75 - i)
        )
    hist = db.history("coffee", hours=24 * 365 * 10)
    assert [round(p.percent) for p in hist] == [75, 74, 73]


def test_history_respects_window(db, sample_config):
    db.sync_slots(sample_config.slots)
    old = (datetime.now(timezone.utc) - timedelta(days=10)).isoformat()
    new = datetime.now(timezone.utc).isoformat()
    db.insert_reading(Reading(slot_id="coffee", ts=old, gross_grams=1, net_grams=1, percent=1))
    db.insert_reading(Reading(slot_id="coffee", ts=new, gross_grams=2, net_grams=2, percent=2))
    hist = db.history("coffee", hours=24)
    assert len(hist) == 1 and hist[0].percent == 2


def test_prune_old_readings(db, sample_config):
    db.sync_slots(sample_config.slots)
    old = (datetime.now(timezone.utc) - timedelta(days=40)).isoformat()
    new = datetime.now(timezone.utc).isoformat()
    db.insert_reading(Reading(slot_id="coffee", ts=old, gross_grams=1, net_grams=1, percent=1))
    db.insert_reading(Reading(slot_id="coffee", ts=new, gross_grams=2, net_grams=2, percent=2))
    deleted = db.prune_old_readings(30)
    assert deleted == 1
    remaining = db.conn.execute("SELECT COUNT(*) c FROM readings").fetchone()["c"]
    assert remaining == 1


def test_prune_disabled_when_zero(db, sample_config):
    db.sync_slots(sample_config.slots)
    old = (datetime.now(timezone.utc) - timedelta(days=999)).isoformat()
    db.insert_reading(Reading(slot_id="coffee", ts=old, gross_grams=1, net_grams=1, percent=1))
    assert db.prune_old_readings(0) == 0
