# M2 — Gesture engine

> **Changed in M3** ([m3-mouse-control.md](m3-mouse-control.md)): the cursor follows the wrist
> alone; off threshold 0.28 (0.50 while pressed); a tracking-quality gate treats low-confidence
> or impossible frames as "no hand"; smoothing `min_cutoff` 0.5 Hz. The numbers below are M2's.

`src/puppetpresent/gestures.py` turns one frame of MediaPipe landmarks (or "no hand") plus a
timestamp into the puppet's state and mouse-style events. It has no camera or OS code, so it is
tested by replaying recorded takes. M3 will turn its events into real mouse input.

```python
engine = GestureEngine()
out = engine.update(world_landmarks, image_landmarks, t_ms)  # or (None, None, t_ms)
out.active  # tracking on?
out.pressed  # button held?
out.cursor  # smoothed (x, y) in 0-1 image coords, or None = frozen
out.events  # e.g. ["activate"], ["press"], ["release", "deactivate"]
```

The live preview (`python -m puppetpresent.preview`) shows it: green border = active, white
circle = cursor, filled red = pressed; events are printed with timestamps.

## How it works

| Piece | Rule | Why |
| --- | --- | --- |
| **Activation** | On when finger spread < 0.24 for 150 ms *with the mouth closed*; off when spread > 0.32 for 300 ms, or no hand for 300 ms | Spread overlaps between puppet and relaxed frame by frame (M1 finding 3), so it needs hysteresis *and* hold times |
| **Mouth** | Open when mouth > 0.9, closed when < 0.5 | M1: closed ≤ 0.34, open ≥ 1.28 in every take |
| **Press / release** | Pressed = active *and* mouth open | One rule covers click, drag and the safety release |
| **Cursor** | Mean of wrist + 4 knuckles in image coords, smoothed with a One Euro filter (min_cutoff 1 Hz, beta 10) | Knuckles barely move when the mouth opens (≤ 0.19 palm lengths); fingertips do |

Safety rules, each covered by a test in `tests/test_gestures.py`:

- Switching off always releases a held button first (`release` before `deactivate`).
- Activation never happens with the mouth already open, so activating never clicks by itself.
- One frame without a hand does not end a drag; losing the hand for 300 ms does.
- The cursor filter restarts on each activation, so the cursor doesn't glide in from where the
  hand was last time.

**Decision: "pointed at the camera" is dropped from activation.** M1 could not measure it
reliably (finding 5); *hand detected + fingers together + mouth closed* is the whole condition.
The `point` readout was removed.

**Double-click needs no gesture code:** two quick press/release pairs at the same spot are a
double-click to Windows (M3 must keep the cursor still enough — see "Watch in M3").

## Choosing the thresholds

The activation thresholds were picked by replaying all eight M1 takes through the real engine
over a grid (on 0.22–0.26, off 0.28–0.35, on-hold 150/250 ms, off-hold 200/300/500 ms):

- The relaxed take **never** activated with any setting (helped by "mouth closed to activate").
- Puppet takes stayed active throughout once off ≥ 0.32 (or off 0.30 with a 500 ms hold).
- Chosen: **on < 0.24 / 150 ms, off > 0.32 / 300 ms** — activates in ~0.2 s, zero drop-outs.

`tests/test_gestures.py` replays every take: puppet takes activate once, never deactivate, and
the first press lands in the OPEN phase; the relaxed take never activates.

## Live test — 2026-12-01

At 30 fps, ~1 m: activation, click, drag, smoothing (still and fast), fast talking, and both
safety checks behaved as designed. As predicted, **loosening the fingers a little does not
switch off; spreading them clearly does** — so the "stop" gesture is *spread your fingers*,
not *relax them*. The brief is updated to match.

## Watch in M3

1. **Drags may end early on wide mouth openings.** In a new 30 fps take (0deg-1m) spread
   exceeded 0.32 in a third of the TALK frames and the engine dropped out once; the live log had
   most switch-offs coinciding with a release (many were deliberate stop / hand-out tests, so
   this is not yet confirmed). If real drags break in M3, options: ignore spread while the mouth
   is open (hand loss still stops), or a higher off-threshold while open.
2. **Click drift.** The anchor shifts up to 0.19 palm lengths (≈ 18 px at 1 m) when the mouth
   opens. If clicks land off-target or double-clicks fail, freeze the cursor for ~150 ms around
   press/release.
3. **Filter tuning.** min_cutoff / beta are set for normalized coords and felt right at 1 m;
   retune once the cursor drives the real screen.
4. **Cursor mapping** (touchscreen mode): the hand can't comfortably reach the frame edges, so M3
   should map a central sub-rectangle of the frame to the screen.
