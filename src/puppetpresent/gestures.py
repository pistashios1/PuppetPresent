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

    mouth:  thumb tip to the index/middle fingertips (0 = closed)
    spread: mean gap between neighbouring fingertips (small = fingers together)
    """
    palm = math.dist(pts[WRIST], pts[MIDDLE_MCP])
    jaw = tuple((a + b) / 2 for a, b in zip(pts[INDEX_TIP], pts[MIDDLE_TIP], strict=True))
    tips = [pts[i] for i in (INDEX_TIP, MIDDLE_TIP, RING_TIP, PINKY_TIP)]
    gaps = [math.dist(a, b) for a, b in zip(tips, tips[1:], strict=False)]
    return {
        "mouth": math.dist(pts[THUMB_TIP], jaw) / palm,
        "spread": sum(gaps) / len(gaps) / palm,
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
        if want_flip and t_ms - self._since >= hold:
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
    apart_above: float = 0.32
    # While the button is held the open mouth pushes spread up (M2 live test), so a drag needs a
    # higher bar to end; relaxed fingers still reach 0.46-0.65 (M1 relaxed take).
    apart_above_pressed: float = 0.45
    together_ms: float = 150
    apart_ms: float = 300
    # Mouth (thumb gap, in palm lengths): closed <= 0.34, open >= 1.28 in every M1 take.
    open_above: float = 0.9
    close_below: float = 0.5
    # Cursor smoothing in normalized image units (0-1 across the frame).
    min_cutoff: float = 1.0
    beta: float = 10.0
    # M3 pointer: this part of the camera frame maps to the whole monitor (the hand can't
    # comfortably reach the frame edges).
    map_x: tuple[float, float] = (0.2, 0.8)
    map_y: tuple[float, float] = (0.15, 0.75)
    # Sticky click, see docs/m3-mouse-control.md. Breakout is a fraction of monitor width because
    # click drift in screen px scales with it: 3% = 77 px at 2560, above every M1 click (<= 63).
    breakout: float = 0.03
    lookback_ms: float = 100
    history_ms: float = 250


@dataclass
class Output:
    active: bool
    pressed: bool
    cursor: tuple[float, float] | None  # normalized image coords; None = frozen
    events: list[str] = field(default_factory=list)  # activate, deactivate, press, release
    mouth: float | None = None  # raw mouth value, so the pointer can see an opening start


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

    def update(self, world: list[Point] | None, image: list[Point] | None, t_ms: float) -> Output:
        """One frame: world/image are MediaPipe's 21 landmarks, or None when no hand was found."""
        events: list[str] = []
        m = pose_metrics(world) if world else None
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
        return Output(active, self.pressed, cursor, events, m["mouth"] if m else None)
