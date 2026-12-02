"""M3 pointer: GestureEngine output -> screen position -> mouse backend. Pure except the backend.

Sticky click: opening the mouth shifts the knuckle anchor a little (M2: up to 0.19 palm lengths,
a few dozen screen px after mapping) and `press` only fires at mouth > 0.9, after most of that
drift. So the cursor freezes as soon as the mouth *starts* to open, at where it was just before,
and stays there through the click, and through the double-click window after it, unless the
hand clearly moves away (a drag). See docs/m3-mouse-control.md.
"""

import math
from collections import deque

from puppetpresent.gestures import Output, Params
from puppetpresent.mouse import MouseBackend, Rect


def map_to_screen(
    cursor: tuple[float, float],
    monitor: Rect,
    map_x: tuple[float, float],
    map_y: tuple[float, float],
) -> tuple[int, int]:
    """Normalized frame coords -> monitor px; the map_x/map_y box of the frame fills the monitor."""

    def axis(v: float, lo: float, hi: float, start: int, size: int) -> int:
        u = min(max((v - lo) / (hi - lo), 0.0), 1.0)
        return start + round(u * (size - 1))

    return (
        axis(cursor[0], *map_x, monitor.left, monitor.width),
        axis(cursor[1], *map_y, monitor.top, monitor.height),
    )


class ClickStabilizer:
    """States: follow (cursor tracks the hand), frozen (held at the anchor), drag.

    After a release the freeze also ends once the hand moves release_px from where it released
    (a double-click keeps the hand still). Leaving a freeze glides to the hand over glide_ms
    instead of jumping. Both are off by default (None / 0); Pointer turns them on.
    """

    def __init__(
        self,
        breakout_px: float,
        lookback_ms: float,
        history_ms: float,
        dbl_ms: float,
        release_px: float | None = None,
        glide_ms: float = 0,
    ):
        self.breakout_px, self.lookback_ms = breakout_px, lookback_ms
        self.history_ms, self.dbl_ms = history_ms, dbl_ms
        self.release_px, self.glide_ms = release_px, glide_ms
        self.reset()

    def reset(self) -> None:
        self.state = "follow"
        self.anchor: tuple[int, int] | None = None
        self._history: deque[tuple[float, tuple[int, int]]] = deque()
        self._was_pressed = False
        self._released_at: float | None = None
        self._released_pos: tuple[int, int] | None = None
        self._glide: tuple[float, tuple[int, int]] | None = None  # (start time, from)

    def _before(self, t: float) -> tuple[int, int]:
        """Latest position at least lookback_ms old (or the oldest we have)."""
        best = self._history[0][1]
        for ht, pos in self._history:
            if ht > t - self.lookback_ms:
                break
            best = pos
        return best

    def update(
        self, t: float, pos: tuple[int, int], opening: bool, pressed: bool
    ) -> tuple[int, int]:
        self._history.append((t, pos))
        while self._history[0][0] < t - self.history_ms:
            self._history.popleft()
        released_now, self._was_pressed = self._was_pressed and not pressed, pressed
        was_frozen = self.state == "frozen"

        if self.state == "follow" and (opening or pressed):
            self.state, self.anchor, self._glide = "frozen", self._before(t), None
        elif self.state == "frozen":
            assert self.anchor is not None  # set on entering the freeze
            far = math.dist(pos, self.anchor) > self.breakout_px
            if pressed:
                if far:
                    self.state = "drag"
            else:
                if released_now:
                    self._released_at, self._released_pos = t, pos
                in_double_click = self._released_at is not None and (
                    t - self._released_at < self.dbl_ms
                )
                moved_on = (
                    self.release_px is not None
                    and self._released_pos is not None
                    and not opening
                    and math.dist(pos, self._released_pos) > self.release_px
                )
                # Breakout, moving on after a click, a false start (mouth closed without a
                # press), or the double-click window ran out. Opening again inside the window
                # keeps the same pixel.
                if far or moved_on or not (opening or in_double_click):
                    self.state = "follow"
                    self._released_at = self._released_pos = None
        elif self.state == "drag" and not pressed:
            self.state = "follow"

        if self.state == "frozen" or was_frozen:
            assert self.anchor is not None  # set on entering a freeze, kept through a drag
            if self.state == "frozen":
                return self.anchor
            # The freeze just ended (follow or drag): glide from where it held.
            if self.glide_ms > 0:
                self._glide = (t, self.anchor)
            if self.state == "follow":
                self.anchor = None
        return self._glided(t, pos)

    def _glided(self, t: float, pos: tuple[int, int]) -> tuple[int, int]:
        """Ease from where the freeze held the cursor to the (moving) hand, no jump."""
        if self._glide is None:
            return pos
        k = (t - self._glide[0]) / self.glide_ms
        if k >= 1:
            self._glide = None
            return pos
        k = 1 - (1 - k) ** 2  # ease-out: quick start, gentle landing
        (x0, y0) = self._glide[1]
        return round(x0 + (pos[0] - x0) * k), round(y0 + (pos[1] - y0) * k)


class Pointer:
    """Drives a mouse backend from engine output; idempotent, so the button can't stay stuck."""

    def __init__(self, mouse: MouseBackend, monitor: Rect, params: Params, dbl_ms: float):
        self.mouse, self.monitor, self.p = mouse, monitor, params
        px_per_frame = monitor.width / (params.map_x[1] - params.map_x[0])  # frame width -> px
        self.stab = ClickStabilizer(
            params.breakout * px_per_frame,
            params.lookback_ms,
            params.history_ms,
            dbl_ms,
            params.release_move * px_per_frame,
            params.glide_ms,
        )
        self.paused = False
        self._last: tuple[int, int] | None = None

    def update(self, out: Output, t_ms: float) -> str:
        """One frame. Returns the pointer state for the overlay."""
        if self.paused or not out.active:
            self.release()
            return "paused" if self.paused else "idle"
        if out.cursor is None:
            # Hand missing or rejected, but the engine is still in its grace period: hold the
            # button and the cursor where they are, or a dropped frame would end a drag and the
            # next frame would re-press somewhere else.
            if not out.pressed:
                self.mouse.release()
            return self.stab.state
        target = map_to_screen(out.cursor, self.monitor, self.p.map_x, self.p.map_y)
        opening = out.mouth is not None and out.mouth > self.p.close_below
        pos = self.stab.update(t_ms, target, opening, out.pressed)
        if pos != self._last:
            self.mouse.move(*pos)
            self._last = pos
        # Follow the engine's state rather than its events, so a missed event self-corrects.
        if out.pressed:
            self.mouse.press()
        else:
            self.mouse.release()
        return self.stab.state

    def release(self) -> None:
        """Safe to call any time: releases a held button and forgets the click in progress."""
        self.mouse.release()
        self.stab.reset()
        self._last = None
