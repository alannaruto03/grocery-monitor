# 🛒 Grocery Monitor

Track grocery stock by **weight** and get the data back to you — a live web
dashboard plus **email alerts** when an item runs low.

Each monitored item is a "slot": a container sitting on its own weight sensor.
The system reads each slot on a schedule, converts the weight to a
percent-remaining (and optional quantity like cups/servings), stores the
history, shows it on a mobile-friendly dashboard, and emails you when a slot
drops below its threshold.

It runs **today with no hardware** using a simulated sensor, and swaps to a real
load cell + HX711 amplifier later with a one-line config change per slot.

## Architecture

```
sensors/  → poller → SQLite (db.py) → FastAPI (app.py) → dashboard (static/)
                  ↘ alerts.py (email when low, with cooldown)
```

- **`grocery_monitor/sensors/`** — `WeightSensor` interface with a
  `SimulatedSensor` (used now) and an `HX711Sensor` (real hardware). A factory
  picks the right one from config.
- **`grocery_monitor/conversion.py`** — pure weight → percent / quantity math.
- **`grocery_monitor/db.py`** — SQLite (WAL) storing slots, readings, alert state.
- **`grocery_monitor/poller.py`** — async loop: read → store → evaluate alerts.
- **`grocery_monitor/alerts.py`** — threshold alerts with cooldown + hysteresis.
- **`grocery_monitor/app.py`** — FastAPI JSON API + static dashboard.
- **`static/`** — HTML/CSS/JS dashboard (Chart.js from CDN, no build step).

## Quick start

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

cp config.example.yaml config.yaml      # then edit slots + email
cp .env.example .env                     # set SMTP_PASSWORD (or leave alerts in dry_run)

python -m grocery_monitor.main           # starts poller + web server
```

Then open:

- Dashboard: <http://localhost:8000>
- API docs (interactive): <http://localhost:8000/docs>
- Raw API: `/api/slots`, `/api/slots/{id}/history?hours=24`, `/api/health`

The shipped `config.example.yaml` uses simulated sensors that slowly deplete
(and auto-restock), so the dashboard shows live movement immediately.

## Configuration

Everything lives in `config.yaml` (gitignored; copy from `config.example.yaml`).
Each slot needs:

| Field | Meaning |
|-------|---------|
| `empty_grams` | Weight of the empty container (tare). |
| `full_grams` | Weight when freshly stocked (calibration reading). |
| `full_quantity` | Optional: amount in `unit` when full (e.g. 80 cups). |
| `low_threshold_pct` | Alert when remaining drops below this percent. |
| `sensor` | `type: simulated` now, or `type: hx711` for real hardware. |

Percent remaining = linear interpolation between `empty_grams` and `full_grams`,
clamped to 0–100.

## Email alerts

- Set `alerts.email` (SMTP host/port/user, from/to addresses) in `config.yaml`.
- Put the SMTP password in the `SMTP_PASSWORD` env var (`.env`), never in the
  config file. For **Gmail**, create an
  [App password](https://support.google.com/accounts/answer/185833) (requires
  2-Step Verification) and use that.
- Start with `alerts.dry_run: true` to log "would email…" without sending; flip
  to `false` once you've confirmed the setup.
- Alerts fire once on the way down, then at most once per `cooldown_minutes`
  while still low, and re-arm only after the level recovers above
  `threshold + recovery_hysteresis_pct`. Alert state is stored in the DB, so it
  survives restarts.

## Switching to real hardware (Raspberry Pi + HX711)

Full wiring, bill of materials, assembly, calibration, and run-on-boot
instructions are in **[HARDWARE.md](HARDWARE.md)**. The short version:

1. Wire a load cell → HX711 amplifier → the Pi's GPIO (one HX711 per slot).
2. On the Pi: `pip install -r requirements-hardware.txt`
3. Calibrate each channel to get its `reference_unit` and `offset`:
   ```bash
   python -m grocery_monitor.calibrate --dout 5 --sck 6 --measure-container
   ```
   It prints a ready-to-paste config snippet.
4. In `config.yaml`, change that slot's `sensor` block to `type: "hx711"` with
   the calibrated values:
   ```yaml
   sensor:
     type: "hx711"
     dout_pin: 5
     sck_pin: 6
     reference_unit: 412.5
     offset: 8400000
   ```
   No code changes — the sensor factory does the rest. Mix simulated and real
   slots freely while you build out hardware.

## Tests

```bash
pytest
```

Covers the conversion math, simulated sensor behavior, the DB layer, the alert
state machine (cooldown/hysteresis with a fake clock), and the HTTP API
(including that the HX711 path raises a clear error when the GPIO libs aren't
installed — so the hardware swap point is verified without a Pi).
