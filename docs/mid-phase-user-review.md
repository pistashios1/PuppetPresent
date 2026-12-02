# User Review - PuppetPresent

*Between Milestones 3 and 4 (see [brief](brief.md)): the prototype and demo work. Mid-phase exploration before building the final app.*

## Recommended setup

* Seated, leaning back, right hand making the "talking puppet" gesture ([bare-handed puppetry](https://tvtropes.org/pmwiki/pmwiki.php/Main/BareHandedPuppetry)).

<p align="center">
    <img src="images/puppet-pose.png" alt="The puppet pose from the front: four fingers together on top, thumb below as the jaw. Left, with MediaPipe's landmarks drawn on; right, the bare hand" width="400" />
</p>

* Sit in the middle of the camera view, as in a video call.
* Hold the right hand at about shoulder height, puppet pointing at the camera (best within 45°, works up to about 80° off centre). Resting the elbow on an armrest helps.
* Run with the `--right` preset (box placed for a resting hand, `--gain 2`):

    | Installed from | Command |
    | --- | --- |
    | Release zip | `.\PuppetPresent.exe --live --right` in the unzipped folder |
    | Source checkout | `python -m puppetpresent.preview --live --right` |

    See the [command reference](puppetpresent_command_reference.md) or `--help` for all arguments.

## Phase review

Current version: v0.0.2-rc2.

* OpenCV (`cv2`) reads the camera.
* Google's MediaPipe finds the hand (`detect_for_video`).
* Only MediaPipe's 21 landmarks per hand (x, y, z numbers) reach the PuppetPresent code, never the image.

<p align="center">
    <img src="images/data_flow.png" alt="Each frame: OpenCV reads and mirrors it, MediaPipe finds 21 landmarks, engine.update decides on/off, press and cursor, OpenCV draws the preview" width="400" />
</p>
<p align="center">
    Data flow, from Claude. With <code>--live</code>, <code>pointer.update</code> then moves the real mouse (SendInput).
</p>

### System design

| Module | Job | Touches the OS |
| --- | --- | --- |
| [preview.py](../src/puppetpresent/preview.py) | Camera loop, MediaPipe, overlay, recording, command line | Camera, window |
| [gestures.py](../src/puppetpresent/gestures.py) | Landmarks → on/off, press/release, smoothed cursor | No |
| [pointer.py](../src/puppetpresent/pointer.py) | Cursor → screen pixels, sticky click, button state | No |
| [mouse.py](../src/puppetpresent/mouse.py) | SendInput, DPI awareness, pause hotkey | Yes (Windows only) |

Only `mouse.py` talks to Windows, so the engine and pointer are tested by replaying recorded hands (no camera, no real mouse).

* **Input.** Camera asked for 1280×720 (`--width`, `--height`), about 30 fps. The frame is mirrored like a selfie.
* **Hand model.** MediaPipe HandLandmarker (float16), video mode, one hand. Downloaded once to `%LOCALAPPDATA%`, checked against a pinned SHA-256; the release zip ships it.
* **Pose numbers.** From MediaPipe's 3D landmarks (metres), divided by palm length so distance to the camera doesn't matter:
  * `mouth`: thumb tip to the index/middle fingertips.
  * `spread`: average gap between neighbouring fingertips.
  * `upright`: how far the wrist-to-knuckle line rises (degrees).
  * `yaw`, `roll`: readouts only, unused so far.
* **On/off.** Each switch must hold for a while (150 ms on, 300 ms off), so one noisy frame can't flip it.
* **Cursor.** Wrist position → One Euro filter (smooths hard at rest, lightly when moving) → map box → primary monitor pixels → SendInput.
* **Sticky click.** The cursor freezes where it was 100 ms before the mouth started opening, so the click lands where you aimed:
  * Moving past 1.8% of the frame width while pressed starts a drag.
  * After a release it stays frozen for a double-click (Windows' double-click time), unless the hand moves away (1.2% of the frame).
  * Leaving a freeze glides to the hand over 120 ms instead of jumping.
* **Safety.** The button is released on pause, on switching off, when tracking drops for good, and on exit, including after an error (not if the process is killed).
* **Checks.** 114 tests, including recorded takes replayed through engine + pointer + a fake mouse. GitHub Actions runs lint, tests and an exe build on every pull request and push to main; a `v*` tag publishes a release zip.

## Functionalities

* **Activation.** The puppet switches on once the hand has looked like a closed puppet for 150 ms:
  * Mouth closed.
  * Index, middle, ring and pinky fingers together: spread below 0.24 (shown in the preview).
  * Hand held up, not flat: the wrist-to-knuckle line rises at least 20° (`upright` in the preview).
  * MediaPipe at least 85% sure of the hand. Frames below that count as "no hand".
* **Deactivation.** It switches off after 300 ms of either:
  * Fingers spread above 0.28 (0.50 while the mouth is open, so a drag isn't dropped by accident).
  * No usable hand: out of view, lying flat, or poorly tracked.

  Opening the mouth never switches it off.
* **Cursor.** Tracking is based on the **wrist**, so moving the fingers barely moves the cursor.
* **Click.** Opening the mouth presses the left button, closing it releases (see [M2 doc](m2-gesture-engine.md)). Two quick flaps double-click; open, move and close to drag.
* **Console.** Each state change prints as `<time in ms> <event>`: `activate`, `deactivate`, `press`, `release`.
* **Keys in the preview window:**
  * `q` or `Esc`: quit.
  * `r`: record the next guided take of landmark data, saved to `recordings/` in the current folder.
  * `p`: step back one take, to redo it.
  * `Ctrl + Alt + Shift + P`: pause/resume `--live`, from any window. See `--hotkey` in the [reference](puppetpresent_command_reference.md).
* **Safeguards.**
  * [Pose and tracking-quality checks](../src/puppetpresent/gestures.py) reject flat or unreliable frames.
  * [Pointer handling](../src/puppetpresent/pointer.py) holds the cursor and button through short tracking gaps and always releases when switched off.
  * [Mouse input](../src/puppetpresent/mouse.py) and the [preview's TRACKING POOR warning](../src/puppetpresent/preview.py).

## Limitations

* Controls the primary monitor only.
* Turning the hand over or hiding a finger can break tracking. Safeguards catch most of it, not all.
* One hand only. With two hands in view the app may follow either; if the tracked hand leaves, the other takes over. (A two-hand demo, with the second hand as a clicker, is in the works.)
* Tracking depends heavily on the camera. Developed with a 720p 30 fps laptop webcam (MSI Crosshair 15).
