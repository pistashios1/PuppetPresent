import pytest

from puppetpresent.preview import scale_box


def test_gain_shrinks_the_box_around_its_centre():
    assert scale_box((0.40, 0.80), 1.0) == pytest.approx((0.40, 0.80))
    assert scale_box((0.40, 0.80), 2.0) == pytest.approx((0.50, 0.70))
    assert scale_box((0.40, 0.80), 0.8) == pytest.approx((0.35, 0.85))


@pytest.mark.parametrize("gain", [0, -1, 0.3])
def test_gain_rejects_zero_negative_and_boxes_bigger_than_the_frame(gain):
    with pytest.raises(ValueError):
        scale_box((0.40, 0.80), gain)
