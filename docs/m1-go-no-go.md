# M1 — Go/no-go: can MediaPipe see the puppet?

The whole interaction model depends on one question: **does MediaPipe reliably track a hand pointed
at the camera in the puppet pose, and can it tell an open mouth from a closed one?** That is the
hardest angle for hand tracking (fingers hide each other, the mouth opens in the depth direction).
This milestone answers it before any gesture code is written.

**Decision (2026-12-01): GO with the facing-camera (0°) pose.** Details below.

## The tool

```powershell
.venv\Scripts\Activate.ps1
python -m puppetpresent.preview
```

First run downloads the MediaPipe hand landmarker model (~8 MB, version 1, from Google's
`storage.googleapis.com/mediapipe-models`, SHA-256 checked) to `%LOCALAPPDATA%\PuppetPresent\`. Options: `--camera 1` for another
webcam, `--min-detection 0.3` to make detection less strict, `--check` to self-test without a camera.

Keys: **q / Esc** quit, **r** start the next guided take, **p** step back one take (to redo it).

### What the readouts mean

| Readout | Meaning |
| --- | --- |
| `detected N%` | Share of the last 60 frames with a hand found |
| `palm Npx` | Wrist → middle knuckle length on screen (shrinks with distance) |
| `mouth` | Thumb tip to index/middle fingertips, in palm lengths (0 = closed) |
| `spread` | Mean gap between neighbouring fingertips, in palm lengths (small = together) |
| `point` | Palm direction vs. the line to the camera — **turned out unreliable (finding 5); removed in M2** |

`mouth` and `spread` (and `point`, while it existed) use MediaPipe's 3D *world* landmarks (metres), so they do not shrink
with distance.

## Test protocol (guided takes)

Press **r** and the tool runs one take, saved as `recordings/<take>.jsonl` (git-ignored):
**GET READY** 6 s (walk into position, not recorded) → **CLOSED** 4 s → **OPEN** 4 s (hold wide)
→ **TALK** 6 s. Every frame is recorded, including frames with no hand, and labelled with its
phase. The bottom line shows the next take; the eight takes are the rows of the table below.

The eight M1 takes are kept in `tests/fixtures/m1/` (landmark coordinates only, no images) so
M2's gesture tests can replay them. To summarise takes, drop the first second of each phase (that is the person reacting to the
prompt) and compare phases: closed vs open mouth, puppet vs relaxed fingers.

## Results — 2026-12-01

Built-in laptop webcam, 1280×720, indoor lighting. Medians per phase after a 1 s reaction trim;
ranges in brackets are the 90th percentile for closed and the 10th percentile for open.
Captured at 10 fps (see finding 4); 30–31 frames per phase.

| Take | Palm px | Detected | Mouth closed | Mouth open | Spread (closed) |
| --- | --- | --- | --- | --- | --- |
| 0deg-0.5m | 122 | 100% | 0.18 (≤ 0.19) | 1.35 (≥ 1.31) | 0.18 |
| 0deg-1m | 82 | 100% | 0.24 (≤ 0.27) | 1.35 (≥ 1.28) | 0.19 |
| 0deg-1.5m | 44 | 100% | 0.18 (≤ 0.23) | 1.43 (≥ 1.41) | 0.19 |
| 0deg-2m | 32 | 100% | 0.29 (≤ 0.34) | 1.42 (≥ 1.37) | 0.20 |
| 45deg-1m | 116 | 100% | 0.12 (≤ 0.14) | 1.63 (≥ 1.61) | 0.17 |
| 45deg-1.5m | 54 | 100% | 0.19 (≤ 0.29) | 1.60 (≥ 1.54) | 0.20 |
| relaxed-1m | 99 | 100% | — | — | 0.30 (0.45 while "open") |
| other-hand-1m | 104 | 100% | 0.14 (≤ 0.16) | 1.48 (≥ 1.43) | 0.19 |

Handedness was stable within every take, but **reversed**: the puppet hand (the tester's right)
came back `Left` in every frame and the other hand `Right` (see finding 6). The fixtures in
`tests/fixtures/m1/` have been corrected to the real hand (`Right` for the puppet takes).

## Findings (inputs to M2)

1. **Detection is not the problem.** 100% of frames in every take, out to 2 m where the palm is
   only 32 px long. The fallback (cropping / zooming around the hand) is not needed for v1.
2. **Mouth open/closed separates cleanly at 0°.** Closed never exceeds 0.34, open never drops below
   1.28. Hysteresis thresholds around *open > 0.9, close < 0.5* fit every take with margin.
3. **Finger spread alone cannot be the activation "safety": puppet and relaxed overlap.** The
   medians separate (puppet 0.17–0.20 mouth closed, 0.24–0.28 open; relaxed 0.30–0.45), but
   frame by frame, with no reaction trim, four puppet takes peak at 0.31–0.37 while talking or
   open (0deg-2m open: 0.37) and relaxed fingers dip to 0.21–0.28. Opening the mouth pushes
   spread up because the index fingertip counts in both the mouth and the spread measurement.
   Index–middle–ring gaps only (no pinky) lower the open-mouth values but still overlap while
   talking (puppet up to 0.37, relaxed down to 0.14). **M2:** activation needs hysteresis *plus*
   a time debounce — e.g. fingers together for ~150 ms to turn on, apart for ~200 ms to turn
   off — and possibly a per-user threshold from calibration (M5).
4. **The webcam ran at 10 fps because of the capture backend, not the computer.** With DirectShow
   the camera only offers uncompressed YUY2 at 720p, which caps it at 10 fps; the default MSMF
   backend gives 30 fps at 1280×720. The preview now uses MSMF. Hand tracking costs ~19 ms/frame,
   so ~50 fps of headroom.
5. **The `point` angle does not work.** It read 55–82° whether the hand pointed straight at the
   camera or at 45°: MediaPipe's world-landmark depth is too weak for this. A 2D cue looked more
   promising — on-screen palm length ÷ knuckle width was 1.26–1.40 at 0° vs 1.60–1.68 at 45°
   (mouth closed) — but it overlaps once the mouth opens. M2 should decide whether
   "pointed at the camera" is needed at all, or whether *hand detected + fingers together* is
   enough of a safety.
6. **MediaPipe's handedness label is flipped on our mirrored frames.** The preview mirrors each
   frame before detection (selfie view), and MediaPipe 1.x then names the opposite hand —
   100% consistently, so it is a convention mismatch, not noise. The preview now swaps the label
   so it names the person's real hand; calibration (M5) can rely on it.

## Decision rule (as planned)

- **Go (0°):** at a usable distance (≥ 1 m), detection ≥ 90% *and* the mouth closed/open ranges do
  not overlap. → **Met at every distance up to 2 m.**
- Fallback (45°): 0° fails but 45° passes. → Not needed; 45° also passes.
- No-go: neither passes.

## Packaging smoke build

The brief lists "MediaPipe + PyInstaller" as a risk, so the preview is also built as an .exe now
(CI's `package-smoke` job does the same on every push):

```powershell
python -m puppetpresent.preview --check   # downloads the model if needed
pyinstaller --noconfirm --onedir --name PuppetPreview `
  --add-data "$env:LOCALAPPDATA\PuppetPresent\hand_landmarker.task;." `
  --collect-all mediapipe src/puppetpresent/preview.py
dist\PuppetPreview\PuppetPreview.exe --check
```

The model is bundled next to the entry script (`;.`), which is where `preview.py` looks first,
before its download cache.

Result 2026-12-01: builds and `--check` passes first try (PyInstaller 6.22.3, MediaPipe 1.2.3).
The `--onedir` bundle is 319 MB because `--collect-all mediapipe` takes everything — trim in M7.
