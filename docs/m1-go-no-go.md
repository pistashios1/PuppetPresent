# M1 — Go/no-go: can MediaPipe see the puppet?

The whole interaction model depends on one question: **does MediaPipe reliably track a hand pointed
at the camera in the puppet pose, and can it tell an open mouth from a closed one?** That is the
hardest angle for hand tracking (fingers hide each other, the mouth opens in the depth direction).
This milestone answers it before any gesture code is written.

## The tool

```powershell
.venv\Scripts\Activate.ps1
python -m puppetpresent.preview
```

First run downloads the MediaPipe hand landmarker model (~8 MB, from Google's
`storage.googleapis.com/mediapipe-models`) next to `preview.py`. Options: `--camera 1` for another
webcam, `--min-detection 0.3` to make detection less strict, `--check` to self-test without a camera.

Keys: **q / Esc** quit, **r** start/stop recording landmarks to `recordings/<time>.jsonl`.

### What the readouts mean

| Readout | Meaning | What we want |
|---|---|---|
| `detected N%` | Share of the last 60 frames with a hand found | ≥ 90% while holding the pose |
| `palm Npx` | Wrist → middle knuckle length on screen | Shows how small the hand gets with distance |
| `mouth` | Thumb tip to index/middle fingertips, in palm lengths (0 = closed) | Open and closed values that never overlap |
| `spread` | Mean gap between neighbouring fingertips, in palm lengths | Clearly lower with fingers together than relaxed |
| `point` | Angle between the palm direction and the line to the camera (0° = straight at it) | Stable, so "pointed at camera" can be detected |

`mouth`, `spread` and `point` use MediaPipe's 3D *world* landmarks (metres), so they do not shrink
with distance and they see depth — which is where a facing-the-camera mouth opens.

## Test protocol

Do this once at a normal desk (laptop camera, room lighting). For each row: hold the pose ~5 s,
then "talk" (open/close) ~5 s. Press **r** before and after each row to record it, and rename the
file to the row name (e.g. `0deg-1m.jsonl`) — M2's tests will replay these.

Record what you see in the table: detection %, the mouth range closed vs open, and notes
(skeleton jumps, fingers mislabelled, lost when the mouth opens…).

### Results — 2026-__-__, camera: ________, resolution: ________, lighting: ________

| Row | Angle | Distance | Palm px | Detected % | Mouth closed | Mouth open | Spread (together) | Notes |
|---|---|---|---|---|---|---|---|---|
| 0deg-0.5m | 0° (straight at camera) | 0.5 m | | | | | | |
| 0deg-1m | 0° | 1 m | | | | | | |
| 0deg-1.5m | 0° | 1.5 m | | | | | | |
| 0deg-2m | 0° | 2 m | | | | | | |
| 45deg-1m | ~45° "conductor" | 1 m | | | | | | |
| 45deg-1.5m | ~45° | 1.5 m | | | | | | |
| relaxed-1m | fingers relaxed / apart | 1 m | | | — | — | (relaxed value) | Should NOT look "together" |
| other-hand | other hand, 0° | 1 m | | | | | | Handedness label correct? |

## Decision rule

- **Go (0°):** at a usable distance (≥ 1 m), detection ≥ 90% *and* the mouth closed/open ranges do
  not overlap. Proceed to M2 with the facing-camera pose.
- **Fallback (45°):** 0° fails but 45° passes. Proceed to M2 with the conductor angle; update the brief.
- **No-go:** neither passes. Try `--min-detection 0.3` and cropping around the hand before
  rethinking the gesture.

Decision: ________ (fill in, then add a line to the brief's decision log)

## Packaging smoke build

The brief lists "MediaPipe + PyInstaller" as a risk, so the preview is also built as an .exe now
(CI's `package-smoke` job does the same on every push):

```powershell
pyinstaller --noconfirm --onedir --name PuppetPreview `
  --add-data "src/puppetpresent/hand_landmarker.task;." `
  --collect-all mediapipe src/puppetpresent/preview.py
dist\PuppetPreview\PuppetPreview.exe --check
```

The model is bundled next to the entry script (`;.`), which is where `preview.py` looks for it.

Result 2026-12-01: builds and `--check` passes first try (PyInstaller 6.22.3, MediaPipe 1.2.3).
The `--onedir` bundle is 319 MB because `--collect-all mediapipe` takes everything — trim in M7.
