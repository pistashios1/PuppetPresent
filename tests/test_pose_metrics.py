import pytest

from puppetpresent.preview import (
    INDEX_TIP,
    MIDDLE_MCP,
    MIDDLE_TIP,
    PINKY_TIP,
    RING_TIP,
    THUMB_TIP,
    pose_metrics,
)


def puppet(mouth_open: float, fingers_dz: float = -0.1):
    """Wrist at origin, 0.1 m palm along z; fingertips together; thumb `mouth_open` below."""
    pts = [(0.0, 0.0, 0.0)] * 21
    pts[MIDDLE_MCP] = (0.0, 0.0, fingers_dz)
    for tip in (INDEX_TIP, MIDDLE_TIP, RING_TIP, PINKY_TIP):
        pts[tip] = (0.0, 0.0, 2 * fingers_dz)
    pts[THUMB_TIP] = (0.0, mouth_open, 2 * fingers_dz)
    return pts


def test_closed_mouth_pointing_at_camera():
    m = pose_metrics(puppet(mouth_open=0.0))
    assert m["mouth"] == pytest.approx(0.0)
    assert m["spread"] == pytest.approx(0.0)
    assert m["point_deg"] == pytest.approx(0.0)


def test_open_mouth_is_measured_in_palm_lengths():
    assert pose_metrics(puppet(mouth_open=0.05))["mouth"] == pytest.approx(0.5)


def test_pointing_away_from_camera_is_180_degrees():
    assert pose_metrics(puppet(0.0, fingers_dz=0.1))["point_deg"] == pytest.approx(180.0)


def test_spread_fingers():
    pts = puppet(0.0)
    pts[PINKY_TIP] = (0.03, 0.0, -0.2)  # pinky 3 cm from ring, others together
    assert pose_metrics(pts)["spread"] == pytest.approx(0.1)  # (0 + 0 + 0.3) / 3
