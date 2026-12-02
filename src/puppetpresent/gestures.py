"""M2 gesture engine: landmarks in, puppet state and mouse-style events out.

No camera, no OS calls: feed it one frame of landmarks at a time with a timestamp, so it can be
tested by replaying recordings (tests/fixtures/m1). Thresholds come from the M1 takes
(docs/m1-go-no-go.md, docs/m2-gesture-engine.md).
"""

import math
from dataclasses import dataclass, field

# MediaPipe hand landmark indices
WRIST, THUMB_TIP = 0, 4
INDEX_MCP, MIDDLE_MCP, RING_MCP, PINKY_MCP = 5, 9, 13, 17
INDEX_TIP, MIDDLE_TIP, RING_TIP, PINKY_TIP = 8, 12, 16, 20
# Cursor anchor. Opening the mouth bends the knuckles, so the wrist moves least: closed->open
# shift max 12.6 camera px vs 20.6 for wrist + 4 knuckles, for +0.16 px jitter (M3 analysis).
# It also ignores wrist flicks, which M4 wants for slide changes.
ANCHOR = (WRIST,)

Point = tuple[float, float, float]


def pose_metrics(pts: list[Point]) -> dict[str, float]:
    """Puppet-pose numbers from 21 world landmarks (metres), scale-free in palm lengths.

    mouth:   thumb tip to the index/middle fingertips (0 = closed)
    spread:  mean gap between neighbouring fingertips (small = fingers together)
    upright: degrees the wrist->middle knuckle line rises above the camera's horizontal
             (puppet ~40-90, hand lying flat on a mouse or desk ~0); world y points down
    yaw:     degrees that line turns sideways from pointing at the camera (sign: image x)
    roll:    degrees the index->pinky knuckle line tilts from level (+ = pinky side lower;
             either hand)
    yaw and roll are raw readouts for testing (preview), best read as changes from your usual
    pose (a puppet at "0 deg" reads yaw ~ -40); nothing uses them yet.
    """
    palm = math.dist(pts[WRIST], pts[MIDDLE_MCP])
    jaw = tuple((a + b) / 2 for a, b in zip(pts[INDEX_TIP], pts[MIDDLE_TIP], strict=True))
    tips = [pts[i] for i in (INDEX_TIP, MIDDLE_TIP, RING_TIP, PINKY_TIP)]
    gaps = [math.dist(a, b) for a, b in zip(tips, tips[1:], strict=False)]
    fwd = [b - a for a, b in zip(pts[WRIST], pts[MIDDLE_MCP], strict=True)]
    side = [b - a for a, b in zip(pts[INDEX_MCP], pts[PINKY_MCP], strict=True)]
    return {
        "mouth": math.dist(pts[THUMB_TIP], jaw) / palm,
        "spread": sum(gaps) / len(gaps) / palm,
        "upright": math.degrees(math.asin(max(-1.0, min(1.0, -fwd[1] / palm)))),
        "yaw": math.degrees(math.atan2(fwd[0], -fwd[2])),
        "roll": math.degrees(math.atan2(side[1], abs(side[0]))),
    }


class Latch:
    """An on/off state that only flips after its condition has held for a while.

    Separate on/off conditions give hysteresis; the hold times debounce single noisy frames.
    """

    def __init__(self, on_ms: float = 0, off_ms: float = 0):
        self.on_ms, self.off_ms = on_ms, off_ms
        self.state = False
        self._since: float | None = None

    def update(self, want_on: bool, want_off: bool, t_ms: float) -> bool:
        want_flip, hold = (want_off, self.off_ms) if self.state else (want_on, self.on_ms)
        if not want_flip:
            self._since = None
        elif self._since is None:
            self._since = t_ms
        if want_flip and self._since is not None and t_ms - self._since >= hold:
            self.state, self._since = not self.state, None
        return self.state


class OneEuroFilter:
    """Casiez et al. 2012: heavy smoothing when still (no jitter), light when moving (no lag).

    min_cutoff (Hz) sets smoothing at rest; beta raises the cutoff with speed (units/s).
    """

    def __init__(self, min_cutoff: float, beta: float, d_cutoff: float = 1.0):
        self.min_cutoff, self.beta, self.d_cutoff = min_cutoff, beta, d_cutoff
        self._x: float | None = None
        self._dx = 0.0
        self._t = 0.0

    @staticmethod
    def _alpha(cutoff: float, dt: float) -> float:
        r = 2 * math.pi * cutoff * dt
        return r / (r + 1)

    def __call__(self, x: float, t_s: float) -> float:
        if self._x is None:
            self._x, self._t = x, t_s
            return x
        dt = max(t_s - self._t, 1e-6)
        dx = (x - self._x) / dt
        self._dx += self._alpha(self.d_cutoff, dt) * (dx - self._dx)
        cutoff = self.min_cutoff + self.beta * abs(self._dx)
        self._x += self._alpha(cutoff, dt) * (x - self._x)
        self._t = t_s
        return self._x


@dataclass
class Params:
    # Fingers together (spread, in palm lengths). Puppet 0.15-0.22 with the mouth closed, but up
    # to 0.37 in single frames while talking; relaxed 0.21-0.65. Chosen by replaying the M1 takes
    # over a grid: no drop-outs in puppet takes, never active in the relaxed take.
    together_below: float = 0.24
    # M3: lowered from 0.32. A relaxed hand hovers around 0.30 and stayed on; with the higher bar
    # while pressed, 0.26-0.32 all keep every puppet take drop-out free (M3 grid, relax retake).
    apart_above: float = 0.28
    # While the button is held the open mouth pushes spread up, so a drag needs a higher bar to end.
    # M3 live test: an open puppet read 0.43-0.50 and cancelled presses at 0.45 (5 in 3 takes);
    # 0.50 gives 0 false cancels and still ends a drag when the palm is clearly spread. With the
    # mouth open, a spread palm can read exactly like an open puppet (fan and spread too), so this
    # cancel isn't reliable for every hand; closing the mouth always releases. Per-user: M5.
    apart_above_pressed: float = 0.50
    together_ms: float = 150
    apart_ms: float = 300
    # Mouth (thumb gap, in palm lengths): closed <= 0.34, open >= 1.28 in every M1 take.
    open_above: float = 0.9
    close_below: float = 0.5
    # Cursor smoothing in normalized image units (0-1 across the frame). M3 live test: the small
    # map box magnifies jitter ~1.7x vs M2, so smooth harder at rest (beta still frees motion).
    min_cutoff: float = 0.5
    beta: float = 10.0
    # M3 pointer: this part of the camera frame maps to the whole monitor. Small, so the hand
    # never twists into angles that track badly; same width and height as a fraction of the
    # 16:9 frame so x and y move at the same speed on a 16:9 screen; shifted right because a right
    # hand sits right of centre in the mirrored view (left hands: pass --map-x 0.25,0.6 until M5
    # calibration flips it); low enough that the hand can rest (M3 live test).
    map_x: tuple[float, float] = (0.40, 0.75)
    map_y: tuple[float, float] = (0.30, 0.65)
    # Sticky click, see docs/m3-mouse-control.md. Breakout is a fraction of the camera frame's
    # width, because click drift is a hand movement: it scales with the map box and monitor the
    # same way. 0.018 = 77 px on a 2560 px monitor with a 0.6-wide box; every M1 click <= 63 px.
    breakout: float = 0.018
    lookback_ms: float = 100
    history_ms: float = 250
    # After a click the cursor stays frozen for the double-click window only while the hand stays
    # near where it released; moving this far follows right away. Every double-click in the takes
    # moved <= 0.011 between release and the 2nd press. (Review: the full 500 ms hold felt laggy.)
    release_move: float = 0.012
    # Leaving a freeze eases to the hand over this long instead of jumping (drag starts jumped
    # 200-600 px at --gain 1.5, blinking the cursor into place).
    glide_ms: float = 120
    # Tracking-quality gate (M3): with the knuckles turned to the camera MediaPipe can output a
    # wrong hand. Such frames count as "no hand". Every committed puppet frame passes (score
    # >= 0.93 for 95%, mouth <= 1.57); glitch stretches fail. A "fingertips toward the camera"
    # check was tried and dropped: it caught no extra glitches and rejected a puppet tilted up,
    # which M4 needs for scrolling.
    min_score: float = 0.85
    max_mouth: float = 2.0  # no real puppet opens this wide (M1 max ~1.7)
    # A hand lying flat (on the real mouse, relaxed on the desk, tilted far down) isn't a puppet,
    # though with fingers together and the thumb off to the side it can read as an open one and
    # hold the button down (M3 review). Every puppet take stays >= 34 deg; hands on the mouse,
    # relaxed low or glitching read ~0. 25 starts cutting into a real drag (16-25 deg briefly).
    min_upright: float = 20.0


@dataclass
class Output:
    active: bool
    pressed: bool
    cursor: tuple[float, float] | None  # normalized image coords; None = frozen
    events: list[str] = field(default_factory=list)  # activate, deactivate, press, release
    mouth: float | None = None  # raw mouth value, so the pointer can see an opening start
    rejected: bool = False  # a hand was found but failed the tracking-quality gate


class GestureEngine:
    def __init__(self, params: Params | None = None):
        self.p = params or Params()
        self.active = Latch(self.p.together_ms, self.p.apart_ms)
        self.mouth = Latch()
        self.pressed = False
        self._new_filters()

    def _new_filters(self) -> None:
        self._fx = OneEuroFilter(self.p.min_cutoff, self.p.beta)
        self._fy = OneEuroFilter(self.p.min_cutoff, self.p.beta)

    def trustworthy(self, score: float, m: dict[str, float]) -> bool:
        return (
            score >= self.p.min_score
            and m["mouth"] <= self.p.max_mouth
            and m["upright"] >= self.p.min_upright
        )

    def update(
        self,
        world: list[Point] | None,
        image: list[Point] | None,
        t_ms: float,
        score: float = 1.0,
    ) -> Output:
        """One frame: world/image are MediaPipe's 21 landmarks, or None when no hand was found;
        score is MediaPipe's handedness confidence for that hand."""
        events: list[str] = []
        m = pose_metrics(world) if world else None
        rejected = m is not None and not self.trustworthy(score, m)
        if rejected:
            # Treat as no hand: the hand-lost rule then releases and switches off within apart_ms.
            m, image = None, None
        # A frame without a hand keeps the mouth as it was: one dropped frame must not end a drag.
        mouth_open = (
            self.mouth.update(m["mouth"] > self.p.open_above, m["mouth"] < self.p.close_below, t_ms)
            if m
            else self.mouth.state
        )
        was_active = self.active.state
        active = self.active.update(
            # Only switch on with the mouth closed, so activating never clicks by itself.
            want_on=m is not None and m["spread"] < self.p.together_below and not mouth_open,
            want_off=m is None
            or m["spread"] > (self.p.apart_above_pressed if self.pressed else self.p.apart_above),
            t_ms=t_ms,
        )
        if active and not was_active:
            events.append("activate")
            self._new_filters()  # don't glide in from where the hand was last time
        # Safety: deactivating always releases a held button, whatever the mouth is doing.
        want_pressed = active and mouth_open
        if want_pressed != self.pressed:
            self.pressed = want_pressed
            events.append("press" if want_pressed else "release")
        if was_active and not active:
            events.append("deactivate")

        cursor = None
        if active and image:
            x = sum(image[i][0] for i in ANCHOR) / len(ANCHOR)
            y = sum(image[i][1] for i in ANCHOR) / len(ANCHOR)
            cursor = (self._fx(x, t_ms / 1000), self._fy(y, t_ms / 1000))
        return Output(active, self.pressed, cursor, events, m["mouth"] if m else None, rejected)
