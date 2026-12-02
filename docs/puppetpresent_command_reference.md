# puppetpresent.preview command reference

*Generated with Claude Docs.*

## How to run it

The same program starts three ways, and every one accepts the arguments below. Without `--live` it only shows the tracking and never touches the mouse.

| From | Command |
| --- | --- |
| Source checkout | `python -m puppetpresent.preview [args]` |
| Installed command (`pip install -e .` or `pipx install git+https://github.com/pistashios1/PuppetPresent`) | `puppetpresent [args]` |
| Release zip | `.\PuppetPresent.exe [args]` in the unzipped folder, or double-click `PuppetPresent - mouse control.cmd`, which runs `PuppetPresent.exe --live` plus any arguments you add |

Reference written after M3, with the `--right`/`--left` presets. Run `--help` for the version you have.

## Arguments

| Argument | Default | What it does |
| --- | --- | --- |
| `--live` | off | Drives the real Windows mouse. Without it the window is preview only. |
| `--map-x START,END` | `0.40,0.75` | Which part of the frame's width maps onto the screen's width. Fractions of the frame, 0 = left edge, 1 = right edge. |
| `--map-y START,END` | `0.30,0.65` | Which part of the frame's height maps onto the screen's height. 0 = top, 1 = bottom. |
| `--gain N` | `1.0` (`2` with `--right`/`--left`) | Cursor speed. Shrinks (N > 1) or grows (N < 1) the box around its centre, so the same hand movement covers more or less screen. Must be above 0, and the grown box must still fit in the frame. |
| `--right` | off | Preset for a right hand resting low (elbow on an armrest): `--map-x 0.5,0.85 --map-y 0.5,0.85 --gain 2`. Can't be combined with `--map-x`/`--map-y`; `--gain` still overrides its speed. |
| `--left` | off | The `--right` preset mirrored for a left hand: `--map-x 0.15,0.5`, same `--map-y` and `--gain`. Not live-tested yet. Can't be combined with `--right`. |
| `--hotkey KEYS` | `ctrl+alt+shift+p` | Pause/resume hotkey (only with `--live`). Modifiers `ctrl`, `alt`, `shift`, `win` joined by `+`, then one letter, digit or `f1`–`f12`. Checked before the camera opens. |
| `--camera N` | `0` | Which webcam to open. Try `1` if the wrong camera starts or none opens. |
| `--width N` | `1280` | Requested capture width in pixels. |
| `--height N` | `720` | Requested capture height in pixels. |
| `--min-detection N` | `0.5` | Hand detection and presence confidence, 0–1. Lower finds the hand more easily but accepts shakier tracking. |
| `--check` | off | Self-test: loads the hand model, runs it on a blank frame, prints `check ok` and exits. No camera needed. |
| `-h`, `--help` | none | Lists the arguments and exits. |

## The map box

Think of the camera frame as a 0–1 grid; the defaults (`--map-x 0.40,0.75 --map-y 0.30,0.65`) select the blue box on the preview.

## How --map-x and --map-y work

The blue box on the preview is the part of the camera view that stands for the whole screen. Your wrist inside the box puts the cursor at the same relative spot on the screen: the box's left edge is the screen's left edge, its centre is the screen's centre.

- **Coordinates are fractions of the preview as you see it.** The preview is mirrored like a selfie, so x = 0 is the left edge of the window and x = 1 the right edge; y = 0 is the top and y = 1 the bottom. The camera resolution doesn't matter.
- **Each flag is a start and an end**, written `START,END` with no space, with `0 ≤ START < END ≤ 1`.
- **Outside the box, the cursor stops at the screen edge.** You never need to reach beyond the box.
- **A smaller box means a faster cursor**, because less hand movement crosses the whole screen. `--gain` does the same thing without moving the box's centre.
- **Keep the box the screen's shape.** On a 16:9 camera and a 16:9 screen, equal widths and heights (like the default 0.35 × 0.35) keep the cursor equally fast in both directions. The preview prints the box's size in pixels at its bottom-left corner.

The maths for each axis: `screen = (hand − START) / (END − START)`, limited to 0–1, then times the screen size.

### Worked examples

| Goal | Arguments | Box (fractions) | Box on a 1280×720 camera |
| --- | --- | --- | --- |
| Default, right hand | none | x 0.40–0.75, y 0.30–0.65 | 448 × 252 px |
| Left hand | `--map-x 0.25,0.6` | x 0.25–0.60, y 0.30–0.65 | 448 × 252 px |
| Faster cursor, same spot | `--gain 1.5` | x 0.458–0.692, y 0.358–0.592 | 299 × 168 px |
| Slower, more precise | `--gain 0.8` | x 0.356–0.794, y 0.256–0.694 | 560 × 315 px |
| Hand held lower | `--map-y 0.45,0.8` | x 0.40–0.75, y 0.45–0.80 | 448 × 252 px |
| Right hand resting low | `--right` | x 0.588–0.763, y 0.588–0.763 | 224 × 126 px |
| Left hand resting low (untested) | `--left` | x 0.238–0.413, y 0.588–0.763 | 224 × 126 px |

The default box sits right of centre because a right hand held in front of you appears there in the mirrored view. `--gain` is applied after `--map-x` and `--map-y`, around their centre.

## Keys while running

| Key | Where | Action |
| --- | --- | --- |
| `q` or `Esc` | preview window | Quit (closing the window also quits) |
| Ctrl+Alt+Shift+P (or your `--hotkey`) | anywhere, with `--live` | Pause or resume mouse control; pausing releases a held button |
| `r` | preview window | Start the next guided recording take, saved as `recordings/<take>.jsonl` in the current folder |
| `p` | preview window | Step back one take, to redo it |

Other ways to stop control without a key: spread your fingers, lay the hand flat, or move it out of view. The window border turns green while the puppet is in control.

## Common recipes

```powershell
# Look at tracking only (safe, never moves the mouse)
puppetpresent

# Control the mouse, right hand, a bit faster
puppetpresent --live --gain 1.5

# Right hand resting on an armrest (recommended setup)
puppetpresent --live --right

# Left-handed
puppetpresent --live --map-x 0.25,0.6

# External webcam, different pause key
puppetpresent --live --camera 1 --hotkey ctrl+alt+f9

# Install check without a camera
puppetpresent --check
```

With the release zip, replace `puppetpresent` with `.\PuppetPresent.exe`.
