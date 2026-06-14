import pytest

from grocery_monitor import calibrate


def test_connect_without_hardware_libs_exits_cleanly():
    # On a non-Pi machine the hx711 lib isn't installed; _connect should exit 2
    # with the install hint rather than raising an opaque ImportError.
    with pytest.raises(SystemExit) as exc:
        calibrate._connect(5, 6)
    assert exc.value.code == 2


def test_main_requires_pins():
    with pytest.raises(SystemExit):
        calibrate.main(["--known-grams", "500"])  # missing --dout/--sck
