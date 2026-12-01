# M3 — Real mouse control

`python -m puppetpresent.preview --live` turns the puppet into the Windows mouse. Without
`--live` the preview behaves as before and never touches the mouse.

```text
camera → MediaPipe → GestureEngine (gestures.py) → Pointer (pointer.py) → Win32Mouse (mouse.py)
                      active / pressed / cursor      map to screen +          SendInput
                                                     sticky click
```

## Design

| Piece | What it does |
| --- | --- |
| `mouse.Win32Mouse` | `SendInput` with `MOVE \| ABSOLUTE \| VIRTUALDESK`; pixels normalized to 0–65535 over the whole virtual desktop (origin can be negative). Press/release are idempotent, so the button can't be sent "down" twice. |
| DPI | `SetProcessDpiAwarenessContext(-4)` (per-monitor v2), falling back to `SetProcessDpiAwareness(2)`. The dev screen reports 1707×960 at 150% until the process is DPI aware, then its real 2560×1440. |
| `mouse.FakeMouse` | Records calls; used by every test. Tests never call `SendInput`. |
| `pointer.map_to_screen` | A box of the camera frame (`map_x`, `map_y`) fills the primary monitor, clamped at the edges. |
| `pointer.ClickStabilizer` | "Sticky click", below. |
| `pointer.Pointer` | Glue: follows the engine's *state* (not its events) every frame, so a missed event self-corrects and the button can't stay stuck. |
| `mouse.PauseHotkey` | Global `RegisterHotKey` on its own thread. Default **Ctrl+Alt+Shift+P** (Ctrl+Alt+P clashed with something on the dev machine); `--hotkey` changes it. |

### Sticky click

Opening the mouth moves the hand a little, and `press` only fires at mouth > 0.9, after most of
that movement. So the cursor freezes as soon as the mouth *starts* to open (mouth > 0.5), at
where it was ~100 ms earlier, and:

- **while pressed** it stays frozen until the hand moves past the **breakout radius** — then it
  follows again: that's a drag;
- **after release** it stays frozen for the Windows double-click time (500 ms here) so a second
  click lands on the same pixel, **unless the hand moves on**: more than `release_move` = 0.012
  of the frame width from where it released (132 px at `--gain 1.5`) follows right away. Every
  double-click in the recordings moved at most 0.011 before its second press;
- **a false start** (mouth closes without a press) unfreezes.

Whenever a freeze ends (after a click, or when a drag breaks out) the cursor **glides** to the
hand over `glide_ms` = 120 ms (ease-out) instead of jumping there in one frame. Added after the
review: at `--gain 1.5` drag starts jumped 200–600 px (up to 1700 px on fast moves) and the
cursor visibly blinked into place; now the biggest one-frame step out of a freeze in the
recordings is 200 px, about what the hand itself moves in a frame on a fast drag. All 22
double-clicks in the replays still land on the same pixel.

### Safety

- Switching off always releases first; so do pausing (also straight from the hotkey thread, in
  case the camera loop is stuck), quitting (`finally`), any exception, and `atexit`.
- Quit with **q** (preview focused). Don't kill the process from Task Manager: that skips the
  release and can leave the button logically down until the real mouse is clicked.
- **UIPI:** Windows blocks input from a normal process into windows running as administrator
  (e.g. an elevated Task Manager). Run PuppetPresent as administrator to control those.

## Numbers behind the choices

### Cursor anchor: the wrist

Click drift = how far the anchor moves between mouth closed and open (M1 takes + one 30 fps take):

| Anchor | Shift, mean / max (camera px) | Jitter when still (median px/frame) |
| --- | --- | --- |
| Wrist + 4 knuckles (M2) | 8.0 / 20.6 | 0.71 |
| **Wrist** | **6.1 / 12.6** | 0.87 |
| Wrist + pinky side | 7.4 / 17.6 | 0.77 |

Opening the mouth bends the knuckles, not the wrist. The wrist also ignores wrist flicks, which M4
wants for slide changes.

### Breakout radius

Drift measured in screen px on the dev monitor (2560 px wide, then-default 0.6-wide box): max
**63 px** across all M1 clicks with the wrist anchor (91 px with the M2 anchor; the handoff's
25–40 px estimate was too small). Drift is a hand movement, so the radius is set in camera-frame
units and scales with the box: **`breakout = 0.018` of the frame width** = 77 px with a 0.6 box,
**132 px with the shipped 0.35 box**. Replaying every take: 0 clicks turned into drags, every
release on its press's pixel, every press within 3 camera px of where the cursor rested.

### Map box and smoothing (tuned live)

| Box (x × y) | Result |
| --- | --- |
| 0.20–0.80 × 0.15–0.75 | Reaching left with the right hand twists it into angles that track badly |
| 0.35–0.75 × 0.20–0.60 | Better; cursor shaky at extreme angles |
| 0.40–0.75 × 0.22–0.57 | Equal width/height (same x/y speed on 16:9), shifted toward the right hand; arm raised too high |
| **0.40–0.75 × 0.30–0.65** | Shipped: same box, lower so the hand can rest (M1 puppets tracked fine down to y = 0.76) |

The small box magnifies jitter (~5.7 screen px per camera px), so smoothing at rest doubled
(`min_cutoff` 1.0 → 0.5 Hz). The preview draws the box. Left-handers: `--map-x 0.25,0.6` until
M5 calibration mirrors it.

### Activation changes

- **Off while pressed: spread > 0.50** (0.28 otherwise). The open mouth pushes spread up. First set
  to 0.45 (from the M1 relaxed take, 0.46–0.65); then in the live test an open puppet read
  0.43–0.50 and 0.45 cancelled presses within 250 ms (5 in 3 takes) and kept missing deliberate
  cancels. 0.50: 0 false cancels, deliberate cancels with a clearly spread palm still work, 0
  drop-outs in every fixture (0.52 starts missing cancels). **Intended, not a workaround**
  (decided after review): a drag should be harder to end by accident than plain tracking. A wide
  spread still cancels; the dependable release is closing the mouth. Ignoring spread completely
  while pressed was considered and turned down.
- **Limit: with the mouth open, a spread palm can look exactly like an open puppet.** In the bug
  takes both read fan angle 42–50°, spread 0.45–0.48, mouth ~1.2 (M1's open puppets: fan 5–29°,
  spread 0.24–0.28 — the way the user opens the puppet drifted). A palm spread to ~0.44 doesn't
  cancel a drag. **Closing the mouth, the hotkey, or pulling the hand away always release.**
  Tried and rejected: subsets of finger gaps (all widen together), fan angle (overlaps).
  Per-user calibration in M5 should learn this boundary.
- **Off: 0.32 → 0.28.** A relaxed hand hovered around 0.30 and stayed on: in the relax retake it
  was active 75% of the relax phase, now 56%, with no puppet drop-outs (grid over 0.26–0.32).
  The first ~2 s of relaxing still read *more* "together" than a puppet (0.13–0.16), so no
  spread threshold can switch off sooner; **spread your fingers** or use the hotkey to stop.

### Tracking-quality gate

Lowering the hand turned the knuckles to the camera and MediaPipe drew a confident but wrong
hand, which clicked erratically and kept the puppet on. A frame now counts as "no hand" (overlay:
**TRACKING POOR**) when **confidence < 0.85** or **mouth > 2.0** (no real puppet opens that wide).
Every committed puppet frame passes (0% rejected); all four glitch takes switch off. A third
check, "fingertips toward the camera", was dropped: it caught no extra glitches and rejected a
puppet tilted up, which M4 needs for scrolling. Signals that did **not** separate glitches:
finger straightness, finger reach, wrist height.

**Hand lying flat (added after review): upright < 20°.** Reaching for the real mouse mid-drag
kept the button held: on the mouse the fingers lie together and the thumb sits off to the side,
which reads like an open puppet. A "leave the map box" rule was planned, but the review takes
showed the wrist never leaves the box (the box was lowered so the hand can rest — exactly where
the mouse is). What does differ is how upright the hand is: the angle of the wrist → middle
knuckle line above the camera's horizontal (`upright` in the preview readout).

| Takes | Lowest upright |
| --- | --- |
| Every puppet take (M1, M3, drag and tilt-right takes) | 34° (5th percentile ≥ 37°) |
| Hand on the real mouse, relaxed low, knuckle glitches, tilted far down | ~0° (often below) |

20° switches off in every reach take (≈0.3 s after the hand goes down) and changes no puppet
take; 25° starts cutting into a real drag. Bonus: a relaxed hand now switches off in 0.3 s
(relax retake: on 21% of the relaxed part, was 70%), and the knuckle glitch takes read flat too.
Tilting the puppet far down (thumb hidden) also counts as flat now, so M4's tilt-down scroll must
stay above 20°. "Upright" is relative to the camera, so a strongly tilted laptop lid shifts it.

## Manual checklist — 2026-12-01

Dev laptop webcam, 2560×1440 primary + 1920 px secondary, right hand.

| Item | 150%, 1 m | 100%, 1 m |
| --- | --- | --- |
| Click a button | ✅ | ✅ |
| Double-click a file in Explorer | ✅ | ✅ |
| Drag a window | ✅ | ✅ (fast moves can drop it, see below) |
| Select text | ✅ | ✅ |
| Spread fingers mid-drag → releases | ✅ | ✅ (but see the "fast drag start" bug below) |
| Hotkey mid-drag → releases | ✅ | ✅ |

**Found after the checklist:** starting a drag by opening the mouth while moving fast, a spread
palm did not cancel and presses dropped on their own. Fixed as far as the data allows (off while
pressed 0.45 → 0.50, see "Activation changes"); the spread palm that reads like an open puppet
remains a known limit.

**2 m: dropped from v1.** Drags dropped and re-grabbed whatever was behind the window, and mouth
openings were often missed. The session log had 4 short on/off flickers in the 2 m part vs 1
before it, and 17 re-activations within 1.5 s of a drop over the whole session. **1.5 m:**
everything worked except tilting the puppet up, which flickered in and out (fine at 1 m).

## Known issues / left to tune

1. **Range is ~1 m.** At 1.5–2 m the hand is small and harder angles drop out. Possible causes to
   check: landmark noise, and gate rejections at distance. M4's tilt-to-scroll will need this.
2. **Fast drags can drop and re-grab.** Part of this was a pointer bug, fixed after review: a
   frame without a usable hand released the real button even though the engine was still
   holding it, and the next frame pressed again (one take sent 7 presses for 3). Now the
   button and cursor hold through the engine's 300 ms grace. What's left: motion blur made the mouth read "closed" for ~343 ms (no
   single-frame flickers: 0 of 17 release→press gaps under 150 ms). A longer release hold would
   make normal drops sluggish; revisit if it bites in practice.
3. **A drop followed by a re-press grabs what's under the cursor.** Idea: after an unplanned
   switch-off, require the mouth closed for a moment before the next press.
4. **Drags start late**: the cursor stays frozen until the breakout (132 px at gain 1, 197 px at
   gain 1.5), then glides to the hand. Short text selections (a few characters) aren't possible
   yet.
5. **Spread palm vs open puppet while dragging** can be indistinguishable (see "Activation
   changes"); needs per-user calibration (M5).
6. **Primary monitor only**; the box is tuned for a right hand.
7. **Dynamic box (idea for M5):** centre the box on where the hand is when the puppet switches on
   (or where it rests during enrollment), so nobody has to reach for a fixed area and left hands
   work without `--map-x`.
8. Breakout, box and smoothing were tuned at 1 m on one laptop; retune with other cameras.
9. **Tilting a closed puppet to the right reads half-open** (mouth 0.4–0.95 in the review take).
   Above 0.9 it presses by itself (once in that take); 0.5–0.9 freezes the cursor (sticky click
   thinks the mouth is starting to open). Idea: a higher open threshold, or calibrate per user.
10. **Tilting outward from the body** drops confidence below 0.85 (gate rejects; a drag ends).
11. **Tracking can switch on outside the map box** (wrist at y 0.80 in one take), cursor pinned
    to the screen edge. Idea: only switch on within reach of the box.
