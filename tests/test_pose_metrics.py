import pytest

from puppetpresent.gestures import (
    INDEX_MCP,
    INDEX_TIP,
    MIDDLE_MCP,
    MIDDLE_TIP,
    PINKY_MCP,
    PINKY_TIP,
    RING_TIP,
    THUMB_TIP,
    pose_metrics,
)


def puppet(mouth_open: float):
    """Wrist at origin, 0.1 m palm along -z; fingertips together; thumb `mouth_open` below."""
    pts = [(0.0, 0.0, 0.0)] * 21
    pts[MIDDLE_MCP] = (0.0, 0.0, -0.1)
    for tip in (INDEX_TIP, MIDDLE_TIP, RING_TIP, PINKY_TIP):
        pts[tip] = (0.0, 0.0, -0.2)
    pts[THUMB_TIP] = (0.0, mouth_open, -0.2)
    return pts


def test_closed_mouth_fingers_together():
    m = pose_metrics(puppet(mouth_open=0.0))
    assert m["mouth"] == pytest.approx(0.0)
    assert m["spread"] == pytest.approx(0.0)


def test_open_mouth_is_measured_in_palm_lengths():
    assert pose_metrics(puppet(mouth_open=0.05))["mouth"] == pytest.approx(0.5)


def test_upright_is_the_palm_angle_above_horizontal():
    assert pose_metrics(puppet(0.0))["upright"] == pytest.approx(0.0)  # pointing at the camera
    pts = puppet(0.0)
    pts[MIDDLE_MCP] = (0.0, -0.1, 0.0)  # knuckles straight above the wrist (world y is down)
    assert pose_metrics(pts)["upright"] == pytest.approx(90.0)


def test_yaw_and_roll():
    pts = puppet(0.0)
    assert pose_metrics(pts)["yaw"] == pytest.approx(0.0)  # pointing at the camera
    pts[MIDDLE_MCP] = (0.1, 0.0, -0.1)  # turned 45 deg toward +x
    pts[INDEX_MCP], pts[PINKY_MCP] = (0.0, 0.0, 0.0), (0.05, 0.0, 0.0)  # knuckles level
    assert pose_metrics(pts)["roll"] == pytest.approx(0.0)
    pts[PINKY_MCP] = (-0.05, 0.05, 0.0)  # pinky side 45 deg lower (other hand: x flipped)
    m = pose_metrics(pts)
    assert m["yaw"] == pytest.approx(45.0)
    assert m["roll"] == pytest.approx(45.0)


def test_spread_fingers():
    pts = puppet(0.0)
    pts[PINKY_TIP] = (0.03, 0.0, -0.2)  # pinky 3 cm from ring, others together
    assert pose_metrics(pts)["spread"] == pytest.approx(0.1)  # (0 + 0 + 0.3) / 3
