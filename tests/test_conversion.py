from grocery_monitor import conversion


def test_net_grams_subtracts_tare_and_clamps():
    assert conversion.net_grams(1250, 250) == 1000
    assert conversion.net_grams(200, 250) == 0  # below empty clamps to 0


def test_percent_full_empty_and_mid():
    assert conversion.percent_remaining(1250, 250, 1250) == 100
    assert conversion.percent_remaining(250, 250, 1250) == 0
    assert conversion.percent_remaining(750, 250, 1250) == 50


def test_percent_clamped_outside_range():
    assert conversion.percent_remaining(1400, 250, 1250) == 100  # over-full
    assert conversion.percent_remaining(100, 250, 1250) == 0  # below empty


def test_percent_zero_span_is_safe():
    assert conversion.percent_remaining(500, 500, 500) == 0.0


def test_estimated_quantity_scales_linearly():
    assert conversion.estimated_quantity(750, 250, 1250, 80) == 40
    assert conversion.estimated_quantity(750, 250, 1250, None) is None


def test_is_below_threshold():
    assert conversion.is_below_threshold(19.9, 20) is True
    assert conversion.is_below_threshold(20.0, 20) is False
