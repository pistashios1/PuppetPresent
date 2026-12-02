import pytest

from puppetpresent.preview import parse_args, scale_box


def test_gain_shrinks_the_box_around_its_centre():
    assert scale_box((0.40, 0.80), 1.0) == pytest.approx((0.40, 0.80))
    assert scale_box((0.40, 0.80), 2.0) == pytest.approx((0.50, 0.70))
    assert scale_box((0.40, 0.80), 0.8) == pytest.approx((0.35, 0.85))


@pytest.mark.parametrize("gain", [0, -1, 0.3])
def test_gain_rejects_zero_negative_and_boxes_bigger_than_the_frame(gain):
    with pytest.raises(ValueError):
        scale_box((0.40, 0.80), gain)


def test_right_preset_sets_the_box_and_gain_2():
    args = parse_args(["--right"])
    assert args.gain == 2.0
    assert args.map_x == pytest.approx((0.5875, 0.7625))
    assert args.map_y == pytest.approx((0.5875, 0.7625))
    assert parse_args(["--right", "--gain", "1"]).map_x == pytest.approx((0.5, 0.85))


def test_left_preset_mirrors_the_right_one():
    assert parse_args(["--left"]).map_x == pytest.approx((0.2375, 0.4125))


@pytest.mark.parametrize("preset", ["--right", "--left"])
@pytest.mark.parametrize("flag", ["--map-x", "--map-y"])
def test_presets_refuse_a_hand_set_box(preset, flag):
    with pytest.raises(SystemExit):
        parse_args([preset, flag, "0.4,0.7"])


def test_defaults_unchanged_without_right():
    args = parse_args([])
    assert args.gain == 1.0
    assert args.map_x == pytest.approx((0.40, 0.75)) and args.map_y == pytest.approx((0.30, 0.65))
