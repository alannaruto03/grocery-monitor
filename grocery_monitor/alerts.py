"""Threshold alerting with cooldown and hysteresis, delivered by email.

Rules per slot, evaluated each poll cycle:
  * Fire an email only when the slot is below threshold AND it is either a fresh
    downward crossing OR the cooldown has elapsed since the last email.
  * Re-arm (so a future dip alerts immediately) only once the level recovers
    above threshold + recovery_hysteresis_pct — this avoids flapping at the edge.
Alert state lives in the DB, so cooldown and the re-arm flag survive restarts.
"""

from __future__ import annotations

import logging
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

from .db import Database
from .models import AlertsConfig, SlotStatus

logger = logging.getLogger(__name__)


def _parse_iso(ts: str | None) -> datetime | None:
    return datetime.fromisoformat(ts) if ts else None


class AlertEngine:
    def __init__(
        self,
        config: AlertsConfig,
        db: Database,
        *,
        now_fn=lambda: datetime.now(timezone.utc),
    ) -> None:
        self._cfg = config
        self._db = db
        self._now = now_fn

    def evaluate(self, statuses: list[SlotStatus]) -> None:
        """Check every slot's latest status and send alerts as needed."""
        if not self._cfg.enabled:
            return
        for status in statuses:
            try:
                self._evaluate_one(status)
            except Exception:  # never let one slot's failure stop the rest
                logger.exception("alert evaluation failed for slot %s", status.id)

    def _evaluate_one(self, status: SlotStatus) -> None:
        now = self._now()
        last_alert_ts, last_below = self._db.get_alert_state(status.id)

        if not status.below_threshold:
            # Re-arm once we've recovered clear of the threshold.
            rearm_at = status.low_threshold_pct + self._cfg.recovery_hysteresis_pct
            if last_below and status.percent >= rearm_at:
                self._db.set_alert_state(
                    status.id, last_alert_ts=last_alert_ts, last_below=False
                )
            return

        # Below threshold: decide whether to send.
        cooldown = timedelta(minutes=self._cfg.cooldown_minutes)
        last_dt = _parse_iso(last_alert_ts)
        fresh_crossing = not last_below
        cooldown_elapsed = last_dt is None or (now - last_dt) >= cooldown

        if not (fresh_crossing or cooldown_elapsed):
            # Still low but within cooldown — record the state, stay quiet.
            self._db.set_alert_state(
                status.id, last_alert_ts=last_alert_ts, last_below=True
            )
            return

        sent = self._send(status)
        # Only advance the cooldown clock on a successful send so a failed send
        # retries next cycle.
        self._db.set_alert_state(
            status.id,
            last_alert_ts=now.isoformat() if sent else last_alert_ts,
            last_below=True,
        )

    def _send(self, status: SlotStatus) -> bool:
        qty = ""
        if status.estimated_quantity is not None and status.unit:
            qty = f" (~{status.estimated_quantity:.1f} {status.unit} left)"
        subject = f"[Grocery Monitor] {status.name} is low: {status.percent:.0f}%"
        body = (
            f"{status.name} has dropped to {status.percent:.1f}% remaining"
            f"{qty}.\n"
            f"Net contents: {status.net_grams:.0f} g. "
            f"Threshold: {status.low_threshold_pct:.0f}%.\n"
            f"Time: {status.last_ts or self._now().isoformat()}\n"
        )

        if self._cfg.dry_run or self._cfg.email is None:
            logger.warning(
                "ALERT (dry-run): %s at %.1f%% — would email %s",
                status.id,
                status.percent,
                (self._cfg.email.to_addrs if self._cfg.email else "<no email configured>"),
            )
            return True

        return self._send_email(subject, body)

    def _send_email(self, subject: str, body: str) -> bool:
        email = self._cfg.email
        assert email is not None
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = email.from_addr
        msg["To"] = ", ".join(email.to_addrs)
        msg.set_content(body)

        try:
            with smtplib.SMTP(email.smtp_host, email.smtp_port, timeout=30) as smtp:
                if email.use_starttls:
                    smtp.starttls()
                if email.username and email.password:
                    smtp.login(email.username, email.password)
                smtp.send_message(msg)
            logger.info("sent low-stock alert: %s", subject)
            return True
        except Exception:
            logger.exception("failed to send alert email")
            return False
