import pytest

from puppetpresent.preview import PHASES, phase_at


def test_phases_follow_in_order_then_end():
    t = 0.0
    for name, seconds in PHASES:
        current, left = phase_at(t + 0.1)
        assert current == name
        assert left == pytest.approx(seconds - 0.1)
        t += seconds
    assert phase_at(t) is None
