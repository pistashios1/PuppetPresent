import json
import math
from pathlib import Path

import pytest

from puppetpresent.gestures import GestureEngine, Output, Params
from puppetpresent.mouse import FakeMouse, Rect
from puppetpresent.pointer import ClickStabilizer, Pointer, map_to_screen

FIXTURES = Path(__file__).parent / "fixtures"
TAKES = sorted(FIXTURES.glob("m1/*.jsonl")) + sorted(FIXTURES.glob("m3/*.jsonl"))
PUPPET_TAKES = [p for p in TAKES if not p.stem.startswith(("relax", "spread", "reach"))]
MON = Rect(0, 0, 2560, 1440)
P = Params()

# --- Mapping (a fixed box, so these test the maths, not the tuned defaults) ------------------
BOX_X, BOX_Y = (0.2, 0.8), (0.15, 0.75)


def test_map_box_corners_hit_monitor_corners():
    assert map_to_screen((0.2, 0.15), MON, BOX_X, BOX_Y) == (0, 0)
    assert map_to_screen((0.8, 0.75), MON, BOX_X, BOX_Y) == (2559, 1439)
    cx, cy = map_to_screen((0.5, 0.45), MON, BOX_X, BOX_Y)
    assert abs(cx - 1279.5) <= 0.5 and abs(cy - 719.5) <= 0.5  # centre sits on a .5 boundary


def test_map_clamps_outside_the_box():
    assert map_to_screen((0.0, 1.0), MON, BOX_X, BOX_Y) == (0, 1439)


def test_map_onto_a_monitor_at_negative_offset():
    left = Rect(-1920, -200, 1920, 1080)
    assert map_to_screen((0.2, 0.15), left, BOX_X, BOX_Y) == (-1920, -200)
    assert map_to_screen((0.8, 0.75), left, BOX_X, BOX_Y) == (-1, 879)


# --- Stabilizer (synthetic) --------------------------------------------------------------------

BREAKOUT = 77


def stab():
    return ClickStabilizer(BREAKOUT, lookback_ms=100, history_ms=250, dbl_ms=500)


def feed(s, t0, frames, step=33):
    """frames: (pos, opening, pressed); returns the output positions."""
    return [s.update(t0 + i * step, *f) for i, f in enumerate(frames)]


def test_freezes_at_the_position_before_the_mouth_started_opening():
    s = stab()
    feed(s, 0, [((100, 100), False, False)] * 10)
    # Mouth starts opening and the anchor drifts down as it does.
    out = feed(s, 330, [((100, 120), True, False), ((100, 140), True, True)])
    assert out == [(100, 100), (100, 100)]


def test_jitter_inside_the_radius_stays_put():
    s = stab()
    feed(s, 0, [((500, 500), False, False)] * 10)
    out = feed(s, 330, [((500 + dx, 500 - dx), True, True) for dx in (10, -30, 50, -20)])
    assert set(out) == {(500, 500)} and s.state == "frozen"


def test_breakout_while_pressed_starts_a_drag():
    s = stab()
    feed(s, 0, [((500, 500), False, False)] * 10)
    feed(s, 330, [((500, 500), True, True)])
    out = feed(s, 363, [((500 + BREAKOUT + 1, 500), True, True), ((700, 500), True, True)])
    assert out == [(578, 500), (700, 500)] and s.state == "drag"


def test_two_quick_clicks_hit_the_identical_pixel():
    s = stab()
    feed(s, 0, [((300, 300), False, False)] * 10)
    first = feed(s, 330, [((300, 310), True, True)] * 3 + [((302, 305), False, False)] * 3)
    # 200 ms later, still inside the 500 ms double-click window, a little drift then click 2.
    second = feed(s, 528, [((305, 303), False, False), ((306, 320), True, True)])
    assert set(first + second) == {(300, 300)}


def test_false_start_unfreezes():
    s = stab()
    feed(s, 0, [((300, 300), False, False)] * 10)
    feed(s, 330, [((300, 310), True, False)] * 2)  # mouth half opens, never presses
    out = feed(s, 396, [((320, 300), False, False)])
    assert out == [(320, 300)] and s.state == "follow"


def test_double_click_window_expires():
    s = stab()
    feed(s, 0, [((300, 300), False, False)] * 10)
    feed(s, 330, [((300, 300), True, True), ((300, 300), False, False)])
    assert feed(s, 1000, [((310, 300), False, False)]) == [(310, 300)]


def smooth_stab():
    return ClickStabilizer(
        BREAKOUT, lookback_ms=100, history_ms=250, dbl_ms=500, release_px=40, glide_ms=120
    )


def test_moving_on_after_a_click_follows_without_waiting_for_the_window():
    s = smooth_stab()
    feed(s, 0, [((300, 300), False, False)] * 10)
    feed(s, 330, [((300, 300), True, True), ((300, 300), False, False)])  # click, released
    feed(s, 396, [((330, 300), False, False)])  # 30 px: could still be a double-click
    assert s.state == "frozen"
    feed(s, 429, [((360, 300), False, False)])  # 60 px from the release, 66 ms after it
    assert s.state == "follow"


def test_a_double_click_with_small_drift_still_hits_the_same_pixel():
    s = smooth_stab()
    feed(s, 0, [((300, 300), False, False)] * 10)
    first = feed(s, 330, [((300, 300), True, True), ((310, 300), False, False)])
    second = feed(s, 396, [((330, 310), False, False), ((335, 305), True, True)])
    assert set(first + second) == {(300, 300)}


def test_leaving_a_freeze_glides_to_the_hand_instead_of_jumping():
    s = smooth_stab()
    feed(s, 0, [((500, 500), False, False)] * 10)
    feed(s, 330, [((500, 500), True, True)])
    out = feed(s, 363, [((900, 500), True, True)] * 6)  # breakout: a drag starts
    xs = [x for x, _ in out]
    assert s.state == "drag" and xs[0] == 500 and xs[-1] == 900  # starts held, ends on the hand
    assert xs == sorted(xs) and all(500 < x < 900 for x in xs[1:4])  # in between, no jump


# --- Pointer ---------------------------------------------------------------------------------


def test_pointer_releases_when_paused_and_when_deactivated():
    m = FakeMouse()
    ptr = Pointer(m, MON, P, 500)
    ptr.update(Output(True, True, (0.5, 0.45), ["press"], 1.4), 0)
    assert m.down
    ptr.paused = True
    assert ptr.update(Output(True, True, (0.5, 0.45), [], 1.4), 33) == "paused"
    assert not m.down
    ptr.paused = False
    ptr.update(Output(True, True, (0.5, 0.45), [], 1.4), 66)
    ptr.update(Output(False, False, None, ["release", "deactivate"]), 99)
    assert not m.down
    assert m.calls[-1] == ("release",)


def test_pointer_holds_the_button_through_a_frame_without_a_hand():
    # The engine stays active and pressed for its grace period but has no cursor: a drag must
    # not drop and re-grab.
    m = FakeMouse()
    ptr = Pointer(m, MON, P, 500)
    ptr.update(Output(True, True, (0.5, 0.45), ["press"], 1.4), 0)
    ptr.update(Output(True, True, None, [], None, rejected=True), 33)
    ptr.update(Output(True, True, (0.5, 0.45), [], 1.4), 66)
    assert m.down
    assert [c for c in m.calls if c[0] != "move"] == [("press",)]


# --- Recorded takes through engine + pointer + FakeMouse ----------------------------------------


def replay(path):
    """Engine + Pointer + FakeMouse over a take. Returns events, mouse calls and, per click,
    (press px, release px, last px the cursor showed before it froze)."""
    engine, m = GestureEngine(P), FakeMouse()
    ptr = Pointer(m, MON, P, 500)
    events, states, clicks = [], [], []
    follow_pos = press_pos = None
    for line in path.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        world, image = (r["world"], r["image"]) if r["hand"] else (None, None)
        out = engine.update(world, image, r["t_ms"], r.get("score", 1.0))
        events += out.events
        n = len(m.calls)
        states.append(ptr.update(out, r["t_ms"]))
        for call in m.calls[n:]:
            if call[0] == "press":
                press_pos = ptr._last
            elif call[0] == "release":
                clicks.append((press_pos, ptr._last, follow_pos))
        if states[-1] == "follow":
            follow_pos = ptr._last
    ptr.release()  # end of session, as the preview's exit path does
    return events, m.calls, states, clicks


@pytest.mark.parametrize("path", PUPPET_TAKES, ids=lambda p: f"{p.parent.name}/{p.stem}")
def test_take_clicks_balance_and_never_drop_out(path):
    events, calls, _, _ = replay(path)
    assert "deactivate" not in events
    buttons = [c[0] for c in calls if c[0] != "move"]
    assert buttons and buttons == ["press", "release"] * (len(buttons) // 2)
    assert buttons.count("press") == events.count("press")  # no extra drop + re-grab


@pytest.mark.parametrize("path", PUPPET_TAKES, ids=lambda p: f"{p.parent.name}/{p.stem}")
def test_take_clicks_land_where_the_cursor_was_before_the_mouth_opened(path):
    _, _, states, clicks = replay(path)
    assert "drag" not in states  # no click was mistaken for a drag
    # Screen px per camera px for the default map box (frame is 1280 px wide).
    scale = MON.width / ((P.map_x[1] - P.map_x[0]) * 1280)
    for press, release, before in clicks:
        assert press == release  # the release lands on the pixel that was pressed
        # ...which is where the cursor rested before the mouth opened: within 3 camera px
        # (M3 data with the 0.6-wide box: max 9.4 screen px = 2.8 camera px).
        assert math.dist(press, before) <= 3 * scale


def test_relaxed_take_sends_nothing():
    events, calls, _, _ = replay(FIXTURES / "m1" / "relaxed-1m.jsonl")
    assert events == [] and calls == []
