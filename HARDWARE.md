# Hardware Setup — Load Cells + HX711 on a Raspberry Pi

This guide takes you from parts to a running monitor with **real** weight
sensors. Each grocery "slot" gets its own load cell + HX711 amplifier; the
software already supports mixing real and simulated slots, so you can convert
one item at a time.

> Software-only? You don't need any of this — the default config uses simulated
> sensors. Come here when you're ready to weigh real groceries.

## 1. How it works

```
   container
   ┌───────┐
   │ beans │
   ├───────┤        4 wires            4 wires (E+ E- A+ A-)
 ══╧═══════╧══  ───────────────►  HX711  ──────────────►  Raspberry Pi GPIO
   load cell      (strain gauge)  amplifier   (VCC GND DT SCK)
```

A **load cell** is a metal bar with a strain gauge that changes resistance
slightly as it flexes under weight. That change is far too small to read
directly, so the **HX711** amplifies and digitizes it. The Pi reads the digital
value over two GPIO pins (data + clock), and Grocery Monitor converts the raw
count into grams using the per-slot calibration numbers.

One HX711 handles **one** load cell (one slot). For multiple slots, use one
HX711 per slot — they share power and ground but each needs its own pair of
data/clock GPIO pins.

## 2. Bill of materials

For **N slots**, per slot:

| Part | Spec / notes | Qty |
|------|--------------|-----|
| Load cell | Bar-type strain gauge. Pick capacity ≥ your full container weight (see §3). Common: 1 kg, 5 kg, 10 kg, 20 kg. | 1 |
| HX711 module | 24-bit ADC breakout (the standard green/red board). | 1 |
| Mounting plates | Two small rigid plates (acrylic/wood/3D-print) to sandwich the load cell — base + platform. | 2 |
| M4/M5 screws + spacers | To bolt the load cell between the plates (load cells are marked which end is fixed vs. load). | set |

Shared across the whole build:

| Part | Spec / notes | Qty |
|------|--------------|-----|
| Raspberry Pi | Any model with the 40-pin GPIO header (Pi Zero 2 W, 3, 4, 5 all fine). | 1 |
| microSD + power supply | Standard Pi boot media and PSU. | 1 |
| Jumper wires | Female–female DuPont, or solder directly. | ~6 per slot |
| Breadboard or perfboard | Optional, to share 3.3 V/GND rails across HX711s. | 1 |

Tools: small screwdriver, soldering iron (most HX711 modules need header pins
soldered), and a **known calibration weight** — anything whose mass you know
(a sealed 500 g / 1 kg bag of sugar, or kitchen-scale–verified object).

## 3. Choosing load cell capacity

Pick a capacity a bit **above** the heaviest your container gets (container +
full contents), but not wildly oversized — resolution drops as capacity rises.

| Item example | Full weight | Good load cell |
|--------------|-------------|----------------|
| Coffee / spices jar | up to ~1 kg | 1 kg |
| Rice / flour canister | up to ~3 kg | 5 kg |
| Dog food bin | up to ~8 kg | 10 kg |

Rule of thumb: choose the smallest standard capacity that comfortably exceeds
your full weight (≈20–50% headroom). Never exceed the rated capacity — it can
permanently deform the cell.

## 4. Wiring

### Load cell → HX711

Bar load cells have four wires. Colors are near-universal:

| Load cell wire | HX711 pad |
|----------------|-----------|
| Red    (E+ / excitation +) | **E+** |
| Black  (E− / excitation −) | **E−** |
| White  (A− / signal −)     | **A−** |
| Green  (A+ / signal +)     | **A+** |

> If readings go **down** when weight goes up, swap the white and green
> (A−/A+) wires — the bridge is simply reversed.

### HX711 → Raspberry Pi (BCM pin numbering)

| HX711 pin | Connect to Pi |
|-----------|---------------|
| VCC | 3.3 V (pin 1) — or 5 V if your module needs it; check the silkscreen |
| GND | Ground (e.g. pin 6) |
| DT (DOUT) | a free GPIO — your slot's `dout_pin` |
| SCK (PD_SCK) | a free GPIO — your slot's `sck_pin` |

### Multiple slots — pin assignment

All HX711 modules share the same 3.3 V and GND rails. Each needs a **unique**
DT and SCK GPIO. A clean set of BCM pins:

| Slot | dout_pin (DT) | sck_pin (SCK) |
|------|---------------|---------------|
| 1 | GPIO 5  | GPIO 6  |
| 2 | GPIO 17 | GPIO 27 |
| 3 | GPIO 23 | GPIO 24 |
| 4 | GPIO 16 | GPIO 26 |

(Any free GPIOs work; just match these to each slot's `sensor` block in
`config.yaml`.)

## 5. Assembling the scale

1. Note the load cell's arrows/labels: one end is **fixed** (bolts to the base
   plate), the other is the **load** end (bolts to the top platform). They must
   attach to *opposite* plates so the bar can flex.
2. Use spacers/standoffs so the bar isn't touching either plate except at its
   mounting holes — it needs room to bend.
3. Bolt the base end to the bottom plate and the load end to the top plate.
4. Keep wires strain-relieved so tugging them doesn't add phantom weight.

## 6. Raspberry Pi software

On the Pi, with this repo cloned:

```bash
sudo apt update && sudo apt install -y python3-venv python3-dev
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pip install -r requirements-hardware.txt     # hx711 + RPi.GPIO (Pi only)
```

GPIO access needs either `sudo` or membership in the `gpio` group
(`sudo usermod -aG gpio $USER`, then re-login). On Pi 5, the `RPi.GPIO`
replacement `rpi-lgpio` may be needed — install it if `RPi.GPIO` errors on boot.

## 7. Calibration (required, per slot)

Each channel needs two measured numbers: `offset` (raw at zero load) and
`reference_unit` (raw counts per gram). Use the built-in tool — run it with the
same GPIO pins you'll use for that slot:

```bash
python -m grocery_monitor.calibrate --dout 5 --sck 6
```

It walks you through:

1. **Remove everything** from the scale → measures `offset`.
2. **Place a known weight** (e.g. a 500 g bag) and enter its grams →
   computes `reference_unit`, then reads the weight back so you can sanity-check.

Add `--measure-container` to also capture `empty_grams` (empty container) and
`full_grams` (filled) for that slot in the same session:

```bash
python -m grocery_monitor.calibrate --dout 5 --sck 6 --measure-container
```

It prints a ready-to-paste snippet, e.g.:

```yaml
    empty_grams: 248.0
    full_grams: 1242.0
    sensor:
      type: "hx711"
      dout_pin: 5
      sck_pin: 6
      reference_unit: 412.5000
      offset: 8400000
```

Repeat for each slot with its own pins.

## 8. Configure and run

Copy the example config and edit each slot to use its calibrated values:

```bash
cp config.example.yaml config.yaml
```

For a real slot, set its `sensor.type` to `hx711` and paste the calibrated
`reference_unit`/`offset` (and the measured `empty_grams`/`full_grams`). On real
hardware, raise the poll interval so you're not hammering the ADC:

```yaml
polling:
  interval_seconds: 60     # 60–300s is plenty for groceries
```

Then run as usual:

```bash
python -m grocery_monitor.main          # dashboard on http://<pi-ip>:8000
```

## 9. Run on boot (systemd)

Create `/etc/systemd/system/grocery-monitor.service` (adjust the user and the
path to your checkout):

```ini
[Unit]
Description=Grocery Monitor
After=network-online.target

[Service]
User=pi
WorkingDirectory=/home/pi/grocery-monitor
EnvironmentFile=/home/pi/grocery-monitor/.env
ExecStart=/home/pi/grocery-monitor/.venv/bin/python -m grocery_monitor.main
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

Enable it:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now grocery-monitor
sudo systemctl status grocery-monitor      # check it's running
journalctl -u grocery-monitor -f           # follow logs / alerts
```

The `.env` file supplies `SMTP_PASSWORD` for email alerts (see the main README).

## 10. Troubleshooting

| Symptom | Likely cause / fix |
|---------|--------------------|
| `HX711 returned no data` | Bad wiring or power. Verify VCC/GND and that DT/SCK match your config pins. |
| Reading goes **down** as weight goes **up** | Swap the A−/A+ (white/green) load cell wires. |
| Values drift or jump wildly | Loose load cell mounting, wires under tension, or a shared/under-powered supply. Strain-relieve wires; give each HX711 a solid 3.3 V/GND. |
| Weight off by a constant amount | Re-run calibration; ensure the scale was truly empty for the `offset` step. |
| Weight off by a scale factor | `reference_unit` wrong — recalibrate with an accurately known weight. |
| Permission / GPIO errors on start | Add the user to the `gpio` group, or run under `sudo`; on Pi 5 install `rpi-lgpio`. |
| Two slots read the same value | Two HX711s share a DT or SCK pin — give each a unique pair. |

## 11. Notes & safety

- Load cells are sensitive: don't exceed rated capacity, and avoid shock loads.
- Let the rig warm up a few seconds before trusting readings (the HX711
  stabilizes after power-on).
- Temperature swings cause small drift; re-tare/recalibrate if you move the rig
  somewhere with a very different temperature.
- Keep liquids away from the HX711 board and connections.
