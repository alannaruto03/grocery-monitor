"""Interactive calibration for a load cell + HX711 channel.

You cannot use a real sensor until you know two numbers for it:

  * ``offset``         — the raw HX711 reading at zero load.
  * ``reference_unit`` — raw counts per gram, so grams = (raw - offset) / reference_unit.

This tool walks you through measuring both (and, optionally, the empty and full
weights of your container) and prints a ready-to-paste ``config.yaml`` snippet.

Run it ON THE RASPBERRY PI, after `pip install -r requirements-hardware.txt`:

    python -m grocery_monitor.calibrate --dout 5 --sck 6

Use the same --dout/--sck pins you will put in config.yaml for that slot.
"""

from __future__ import annotations

import argparse
import sys

_INSTALL_HINT = (
    "Calibration needs the 'hx711' and 'RPi.GPIO' packages on a Raspberry Pi.\n"
    "Install them with:  pip install -r requirements-hardware.txt"
)

# How many samples to average for each measurement. More = steadier but slower.
SAMPLES = 30


def _connect(dout: int, sck: int):
    try:
        from hx711 import HX711  # type: ignore
    except ImportError:
        print(_INSTALL_HINT, file=sys.stderr)
        raise SystemExit(2)
    return HX711(dout_pin=dout, pd_sck_pin=sck)


def _raw_mean(hx, samples: int = SAMPLES) -> float:
    raw = hx.get_raw_data_mean(readings=samples)
    if raw is None or raw is False:
        print(
            "ERROR: HX711 returned no data. Check wiring, power, and that the "
            "DOUT/SCK pins are correct.",
            file=sys.stderr,
        )
        raise SystemExit(1)
    return float(raw)


def _prompt(message: str) -> None:
    try:
        input(message)
    except (EOFError, KeyboardInterrupt):
        print("\nCalibration cancelled.", file=sys.stderr)
        raise SystemExit(130)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Calibrate a load cell + HX711 channel for Grocery Monitor."
    )
    parser.add_argument("--dout", type=int, required=True, help="HX711 DOUT/DT GPIO (BCM)")
    parser.add_argument("--sck", type=int, required=True, help="HX711 SCK/SCLK GPIO (BCM)")
    parser.add_argument(
        "--known-grams",
        type=float,
        default=None,
        help="weight of your calibration object in grams (skip the prompt)",
    )
    parser.add_argument(
        "--measure-container",
        action="store_true",
        help="also measure empty_grams and full_grams for the slot",
    )
    args = parser.parse_args(argv)

    print(f"Connecting to HX711 on DOUT={args.dout}, SCK={args.sck} ...")
    hx = _connect(args.dout, args.sck)

    # --- Step 1: zero load -> offset ------------------------------------- #
    _prompt("\nStep 1/2: Remove EVERYTHING from the scale, then press Enter...")
    offset = _raw_mean(hx)
    print(f"  offset (raw zero) = {offset:.0f}")

    # --- Step 2: known weight -> reference_unit -------------------------- #
    known = args.known_grams
    if known is None:
        _prompt(
            "\nStep 2/2: Place a known weight on the scale (e.g. a 500 g bag).\n"
            "Press Enter when it is on and settled..."
        )
        known = float(input("  Enter the known weight in grams: ").strip())
    else:
        _prompt(
            f"\nStep 2/2: Place your {known:g} g calibration weight on the scale, "
            "then press Enter..."
        )

    if known <= 0:
        print("ERROR: known weight must be positive.", file=sys.stderr)
        raise SystemExit(1)

    loaded = _raw_mean(hx)
    reference_unit = (loaded - offset) / known
    if reference_unit == 0:
        print(
            "ERROR: no change in reading between zero and loaded — the load cell "
            "may be wired wrong or not bearing the weight.",
            file=sys.stderr,
        )
        raise SystemExit(1)

    print(f"  raw under load    = {loaded:.0f}")
    print(f"  reference_unit    = {reference_unit:.4f}  (raw counts per gram)")

    # Sanity read-back.
    measured = (loaded - offset) / reference_unit
    print(f"  read-back check   = {measured:.1f} g (should be ~{known:g} g)")

    # --- Optional: container empty/full ---------------------------------- #
    empty_grams = full_grams = None
    if args.measure_container:
        _prompt("\nOptional: place your EMPTY container, then press Enter...")
        empty_grams = (_raw_mean(hx) - offset) / reference_unit
        print(f"  empty_grams = {empty_grams:.1f}")
        _prompt("Now FILL the container, then press Enter...")
        full_grams = (_raw_mean(hx) - offset) / reference_unit
        print(f"  full_grams  = {full_grams:.1f}")

    # --- Emit config snippet --------------------------------------------- #
    print("\n" + "=" * 60)
    print("Paste this into the slot's config in config.yaml:\n")
    if empty_grams is not None and full_grams is not None:
        print(f"    empty_grams: {empty_grams:.1f}")
        print(f"    full_grams: {full_grams:.1f}")
    print("    sensor:")
    print('      type: "hx711"')
    print(f"      dout_pin: {args.dout}")
    print(f"      sck_pin: {args.sck}")
    print(f"      reference_unit: {reference_unit:.4f}")
    print(f"      offset: {offset:.0f}")
    print("=" * 60)


if __name__ == "__main__":
    main()
