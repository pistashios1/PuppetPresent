import json
import math
import random
import statistics
from pathlib import Path

import pytest

from puppetpresent.gestures import (
    INDEX_TIP,
    MIDDLE_MCP,
    MIDDLE_TIP,
    PINKY_TIP,
    RING_TIP,
    THUMB_TIP,
    GestureEngine,
    Latch,
    OneEuroFilter,
)

FIXTURES = Path(__file__).parent / "fixtures" / "m1"
PUPPET_TAKES = sorted(p for p in FIXTURES.glob("*.jsonl") if p.stem != "relaxed-1m")


# --- Latch -------------------------------------------------------------------------------------


def test_latch_needs_condition_held_for_the_whole_hold_time():
    latch = Latch(on_ms=150, off_ms=300)
    assert not latch.update(True, False, 0)
    assert not latch.update(True, False, 100)
    assert latch.update(True, False, 150)
    assert latch.update(False, True, 200)  # off needs 300 ms
    assert latch.update(False, False, 250)  # interrupted: the off timer restarts
    assert latch.update(False, True, 300)
    assert latch.update(False, True, 599)
    assert not latch.update(False, True, 600)


def test_latch_hysteresis_holds_state_between_thresholds():
    latch = Latch()
    assert latch.update(True, False, 0)
    assert latch.update(False, False, 1)  # neither condition: keep state
    assert not latch.update(False, True, 2)


# --- One Euro filter ---------------------------------------------------------------------------


def test_one_euro_reduces_jitter_when_still():
    rng = random.Random(0)
    f = OneEuroFilter(min_cutoff=1.0, beta=10.0)
    raw = [0.5 + rng.gauss(0, 0.005) for _ in range(90)]
    out = [f(x, i / 30) for i, x in enumerate(raw)]
    assert statistics.stdev(out[30:]) < statistics.stdev(raw[30:]) / 3


def test_one_euro_follows_fast_motion_with_little_lag():
    f = OneEuroFilter(min_cutoff=1.0, beta=10.0)
    for i in range(30):  # sweep across the frame in one second
        out = f(i / 30, i / 30)
    assert out == pytest.approx(29 / 30, abs=0.05)


# --- Engine on synthetic hands -----------------------------------------------------------------


def hand(mouth: float = 0.0, spread: float = 0.0, upright: float = 50.0):
    """World landmarks: 0.1 m palm; fingertips `spread` apart, thumb `mouth` below (palm units).

    Built pointing at the camera (-z), then raised `upright` degrees (world y points down)."""
    pts = [(0.0, 0.0, 0.0)] * 21
    pts[MIDDLE_MCP] = (0.0, 0.0, -0.1)
    for i, tip in enumerate((INDEX_TIP, MIDDLE_TIP, RING_TIP, PINKY_TIP)):
        pts[tip] = (i * spread * 0.1, 0.0, -0.2)
    pts[THUMB_TIP] = (0.0, mouth * 0.1, -0.2)
    c, s = math.cos(math.radians(upright)), math.sin(math.radians(upright))
    return [(x, y * c + z * s, -y * s + z * c) for x, y, z in pts]


IMAGE = [(0.5, 0.5, 0.0)] * 21


def run(engine, frames, start=0, step=33):
    """Feed (world or None) frames 33 ms apart; return all events in order."""
    events = []
    for i, world in enumerate(frames):
        out = engine.update(world, IMAGE if world else None, start + i * step)
        events += out.events
    return events, out


def test_activates_after_fingers_held_together():
    events, out = run(GestureEngine(), [hand()] * 6)
    assert events == ["activate"]
    assert out.active and out.cursor == pytest.approx((0.5, 0.5))


def test_opening_and_closing_mouth_presses_and_releases():
    e = GestureEngine()
    run(e, [hand()] * 6)
    events, _ = run(e, [hand(mouth=1.4)] * 3 + [hand(mouth=0.2)] * 3, start=1000)
    assert events == ["press", "release"]


def test_never_activates_with_mouth_open():
    events, out = run(GestureEngine(), [hand(mouth=1.4)] * 20)
    assert events == [] and not out.active and out.cursor is None


def test_relaxing_fingers_releases_before_deactivating():
    e = GestureEngine()
    run(e, [hand()] * 6)
    run(e, [hand(mouth=1.4)] * 2, start=1000)
    events, out = run(e, [hand(mouth=1.4, spread=0.6)] * 15, start=2000)
    assert events == ["release", "deactivate"]
    assert not out.pressed and out.cursor is None


def test_one_dropped_frame_does_not_end_a_drag():
    e = GestureEngine()
    run(e, [hand()] * 6)
    events, out = run(e, [hand(mouth=1.4), None, hand(mouth=1.4)], start=1000)
    assert events == ["press"] and out.pressed


def test_losing_the_hand_releases_and_deactivates():
    e = GestureEngine()
    run(e, [hand()] * 6)
    run(e, [hand(mouth=1.4)] * 2, start=1000)
    events, out = run(e, [None] * 15, start=2000)
    assert events == ["release", "deactivate"]


# --- Engine on the recorded M1 takes -----------------------------------------------------------


def replay(path):
    e, timeline = GestureEngine(), []
    for line in path.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        out = e.update(r["world"], r["image"], r["t_ms"], r.get("score", 1.0))
        timeline += [(r["t_ms"], r["phase"], ev) for ev in out.events]
    return timeline


@pytest.mark.parametrize("path", PUPPET_TAKES, ids=lambda p: p.stem)
def test_puppet_take_activates_once_and_clicks_only_when_talking(path):
    timeline = replay(path)
    events = [ev for _, _, ev in timeline]
    assert events[0] == "activate" and events.count("activate") == 1
    assert "deactivate" not in events
    presses = [(phase, t) for t, phase, ev in timeline if ev == "press"]
    assert presses and all(phase in ("open", "talk") for phase, _ in presses)
    # The first press comes from the OPEN prompt, not from noise during CLOSED.
    assert presses[0][0] == "open"


def test_relaxed_take_never_activates():
    assert replay(FIXTURES / "relaxed-1m.jsonl") == []


# --- Tracking-quality gate ---------------------------------------------------------------------


def run_scored(engine, frames, start=0, step=33):
    """frames: (world, score); returns events and the last output."""
    events = []
    for i, (world, score) in enumerate(frames):
        out = engine.update(world, IMAGE, start + i * step, score)
        events += out.events
    return events, out


def tilted_up():
    """The same puppet pointing at the ceiling: palm and fingers along -y, not toward the camera."""
    return hand(upright=90)


@pytest.mark.parametrize(
    "bad",
    [(hand(), 0.6), (hand(mouth=3.0), 1.0), (hand(upright=5), 1.0)],
    ids=["low confidence", "impossible mouth", "hand lying flat"],
)
def test_untrustworthy_frames_are_rejected_and_cannot_activate(bad):
    events, out = run_scored(GestureEngine(), [bad] * 20)
    assert events == [] and out.rejected and not out.active


def test_a_puppet_tilted_up_stays_tracked():
    # M3 live test: an earlier "fingertips toward the camera" check rejected this; M4 scrolls
    # with tilt, so it must keep working.
    events, out = run_scored(GestureEngine(), [(tilted_up(), 1.0)] * 10)
    assert events == ["activate"] and out.active and not out.rejected


def test_glitch_during_a_drag_releases_and_switches_off():
    e = GestureEngine()
    run_scored(e, [(hand(), 1.0)] * 6)
    run_scored(e, [(hand(mouth=1.4), 1.0)] * 2, start=1000)
    events, out = run_scored(e, [(hand(mouth=3.0), 0.6)] * 15, start=2000)
    assert events == ["release", "deactivate"] and not out.pressed


def test_reaching_for_the_real_mouse_mid_drag_releases():
    """M3 review take: drag with the puppet, then the hand goes down onto the real mouse. Lying
    there with the fingers together and the thumb on the mouse's side it read as an open puppet
    and held the button down; the wrist stayed inside the map box, so only "flat" catches it."""
    e, rows = GestureEngine(), []
    for line in (FIXTURES.parent / "m3" / "reach-for-mouse.jsonl").read_text("utf-8").splitlines():
        r = json.loads(line)
        world, image = (r["world"], r["image"]) if r["hand"] else (None, None)
        rows.append((r["t_ms"], e.update(world, image, r["t_ms"], r.get("score", 1.0))))
    t0 = rows[0][0]
    drag = [o for t, o in rows if 1000 <= t - t0 <= 5000]  # puppet dragging, before the reach
    assert all(o.pressed and not o.rejected for o in drag)
    assert not rows[-1][1].pressed and not rows[-1][1].active  # on the mouse at the end
    assert any(ev == "deactivate" for t, o in rows if t - t0 < 7000 for ev in o.events)


def test_relaxing_switches_off_and_the_puppet_part_is_never_rejected():
    """M3 retake: puppet with the hand lowered a little (first 5 s), then the hand relaxes down.

    The phase labels are M1 prompts: the mouth never opens here (<= 0.52), and from 5.2 s the
    hand lies flat (upright ~0), i.e. it is already relaxing during "open"."""
    e, rows = GestureEngine(), []
    for line in (FIXTURES.parent / "m3" / "relax-low.jsonl").read_text("utf-8").splitlines():
        r = json.loads(line)
        out = e.update(r["world"], r["image"], r["t_ms"], r.get("score", 1.0))
        rows.append((r["t_ms"], out))
    t0 = rows[0][0]
    puppet = [o for t, o in rows if t - t0 < 5000]
    relaxed = [o for t, o in rows if t - t0 >= 5200]
    assert not any(o.rejected for o in puppet)
    assert all(o.active for o in puppet[10:])  # on after the first few frames, never dropped
    assert not relaxed[-1].active
    # Relaxed fingers first read like a puppet (spread 0.13-0.16): spread alone kept the hand on
    # 70% of this part; the flat-hand gate switches it off at 5.5 s, so 21% (two short
    # re-activations while the hand passes upright). Guard against regressions.
    assert sum(o.active for o in relaxed) / len(relaxed) <= 0.3


def test_opening_the_mouth_does_not_cancel_the_press():
    """M3 bug demo: an open puppet read spread 0.43-0.50 and 0.45 cancelled presses within 250 ms.

    Also covers a clearly spread palm (>= 0.50) still ending a drag. A palm spread only to ~0.44
    (2-8 s in this take) reads like an open puppet and does NOT cancel: a known limit (M5)."""
    e, events = GestureEngine(), []
    lines = (FIXTURES.parent / "m3" / "spread-cancel-demo.jsonl").read_text("utf-8").splitlines()
    for line in lines:
        r = json.loads(line)
        world, image = (r["world"], r["image"]) if r["hand"] else (None, None)
        out = e.update(world, image, r["t_ms"], r.get("score", 1.0))
        events += [(r["t_ms"], r["phase"], ev) for ev in out.events]
    presses = [t for t, _, ev in events if ev == "press"]
    offs = [t for t, _, ev in events if ev == "deactivate"]
    assert presses
    assert not any(0 <= off - press < 500 for press in presses for off in offs)
    assert any(ph == "talk" and ev == "deactivate" for _, ph, ev in events)
