from grocery_monitor.alerts import AlertEngine
from grocery_monitor.models import AlertsConfig, SlotStatus


def status(percent, *, threshold=20, sid="coffee"):
    return SlotStatus(
        id=sid, name="Coffee", unit="cups", percent=percent, net_grams=percent * 10,
        gross_grams=percent * 10 + 250, estimated_quantity=percent * 0.8,
        low_threshold_pct=threshold, below_threshold=percent < threshold,
        last_ts="2026-01-01T00:00:00+00:00",
    )


def make_engine(db, sample_config, clock, **overrides):
    db.sync_slots(sample_config.slots)
    params = dict(
        enabled=True, dry_run=True, cooldown_minutes=60, recovery_hysteresis_pct=5,
    )
    params.update(overrides)
    cfg = AlertsConfig(**params)
    sent = []
    engine = AlertEngine(cfg, db, now_fn=clock)
    # Count "sends" by spying on _send (dry-run returns True).
    orig = engine._send
    engine._send = lambda s: (sent.append(s.id) or orig(s))  # type: ignore
    return engine, sent


def test_fires_on_downward_crossing(db, sample_config, clock):
    engine, sent = make_engine(db, sample_config, clock)
    engine.evaluate([status(15)])
    assert sent == ["coffee"]
    _, last_below = db.get_alert_state("coffee")
    assert last_below is True


def test_suppressed_within_cooldown(db, sample_config, clock):
    engine, sent = make_engine(db, sample_config, clock)
    engine.evaluate([status(15)])  # fires
    clock.advance(minutes=30)  # still within 60-min cooldown
    engine.evaluate([status(14)])  # suppressed
    assert sent == ["coffee"]


def test_refires_after_cooldown(db, sample_config, clock):
    engine, sent = make_engine(db, sample_config, clock)
    engine.evaluate([status(15)])
    clock.advance(minutes=61)
    engine.evaluate([status(14)])
    assert sent == ["coffee", "coffee"]


def test_no_alert_above_threshold(db, sample_config, clock):
    engine, sent = make_engine(db, sample_config, clock)
    engine.evaluate([status(50)])
    assert sent == []


def test_rearm_requires_hysteresis(db, sample_config, clock):
    engine, sent = make_engine(db, sample_config, clock)
    engine.evaluate([status(15)])  # fires, last_below=True
    # Recover to just above threshold but within hysteresis band -> not re-armed.
    engine.evaluate([status(23)])  # threshold 20 + hysteresis 5 = 25
    _, last_below = db.get_alert_state("coffee")
    assert last_below is True
    # Recover clear of hysteresis -> re-armed.
    engine.evaluate([status(26)])
    _, last_below = db.get_alert_state("coffee")
    assert last_below is False
    # A fresh dip alerts immediately despite cooldown not elapsing.
    engine.evaluate([status(15)])
    assert sent == ["coffee", "coffee"]


def test_disabled_engine_does_nothing(db, sample_config, clock):
    engine, sent = make_engine(db, sample_config, clock, enabled=False)
    engine.evaluate([status(1)])
    assert sent == []


def test_send_failure_does_not_advance_cooldown(db, sample_config, clock):
    db.sync_slots(sample_config.slots)
    cfg = AlertsConfig(enabled=True, dry_run=False, email=None, cooldown_minutes=60)
    # email=None with dry_run False would fail AppConfig validation, but the
    # engine itself treats a failed send by not advancing last_alert_ts.
    engine = AlertEngine(cfg, db, now_fn=clock)
    engine._send = lambda s: False  # simulate SMTP failure
    engine.evaluate([status(15)])
    last_ts, last_below = db.get_alert_state("coffee")
    assert last_ts is None  # cooldown clock not advanced
    assert last_below is True
