# PuppetPresent

Turn your hand into a talking puppet — and the puppet into a mouse.

PuppetPresent is a Windows desktop app that tracks a bare hand held in a "talking puppet" shape through your webcam and uses it to drive the cursor: move the puppet to move the pointer, open its mouth to click, flick to change slides. Built for presenting from a relaxed, stepped-back position.

<p align="center">
    <img src="docs/images/puppet-pose.png" alt="The puppet pose from the front: four fingers together on top, thumb below as the jaw. Left, with MediaPipe's landmarks drawn on; right, the bare hand" width="400" />
</p>

> **Status:** early development (v0.0.2-rc1). M3 done: the puppet drives the real mouse at about 1 m (click, double-click, drag). Next is M4: slide flicks and scrolling.

## Download (Windows, no Python needed)

1. Get the latest `PuppetPresent-<version>-win64.zip` from [Releases](https://github.com/pistashios1/PuppetPresent/releases) and unzip it anywhere.
2. Double-click **`PuppetPresent - mouse control.cmd`** in the unzipped folder. `PuppetPresent.exe` on its own only shows the tracking.
3. **"Windows protected your PC"**: click **More info → Run anyway**. The exe isn't code-signed yet, so SmartScreen doesn't know it.

The folder is about 320 MB (MediaPipe); a smaller build and a Microsoft Store release are planned for M7.

## Try it

**Recommended setup:** seated, leaning back, right elbow on an armrest, hand at about shoulder height with the puppet pointing at the camera (best within 45°). Sit in the middle of the camera view, as in a video call.

| Installed from | Command |
| --- | --- |
| Release zip | `.\PuppetPresent.exe --live --right` in the unzipped folder |
| [Developer install](#development-setup) | `puppetpresent --live --right` (or `python -m puppetpresent.preview --live --right`) |

* **Switch on:** make the puppet (four fingers together, thumb below) inside the blue box on the preview, mouth closed. A green border means it controls the mouse.
* **Click:** open the mouth to press, close it to release. Two quick flaps double-click; open, move and close to drag.
* **Stop:** drop your hand flat (e.g. back onto the real mouse), spread your fingers, or press **Ctrl+Alt+Shift+P** to pause/resume. Quit with **q** in the preview window.
* **Tuning:** `--gain 1.5` for a faster cursor; without `--right`, left-handed users add `--map-x 0.25,0.6` (a `--left` preset exists, untested). All arguments: [command reference](docs/puppetpresent_command_reference.md).
* Without `--live` the preview only shows the tracking and never touches the mouse.

## How it works

<p align="center">
    <img src="docs/images/data_flow.png" alt="Each frame: OpenCV reads and mirrors it, MediaPipe finds 21 landmarks, engine.update decides on/off, press and cursor, OpenCV draws the preview" width="400" />
</p>

* OpenCV reads the camera; Google's MediaPipe finds 21 landmarks per hand. Only those numbers reach the PuppetPresent code, never the image.
* The gesture engine turns them into on/off, press/release and a smoothed cursor that follows the **wrist**; with `--live`, SendInput moves the real mouse.
* Details, numbers and safeguards: [user review](docs/mid-phase-user-review.md).

## Limitations

* Controls the primary monitor only.
* Turning the hand over or hiding a finger can break tracking. Safeguards catch most of it, not all.
* One hand only; with two hands in view it may follow either.
* Tracking depends heavily on the camera. Developed with a 720p 30 fps laptop webcam.
* Windows won't let it control windows running as administrator unless PuppetPresent runs as administrator too.

## Development setup

Requires Python 3.12. The app targets Windows (mouse control uses Win32); the hand-tracking preview runs on any OS.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pre-commit install
```

Just want the command, without cloning? `pipx install git+https://github.com/pistashios1/PuppetPresent`, then `puppetpresent --live`.

Run the checks:

```powershell
ruff check .
ruff format --check .
pytest
```

Build the exe locally (same script as CI): `./scripts/build-exe.ps1` → `dist\PuppetPresent\`.

### Releasing

`version` in `pyproject.toml` is the single source of truth; the tag only confirms it.

1. Set `version` (e.g. `0.1.0`, or `0.1.0rc1` for a pre-release) and merge that to main.
2. Tag the commit and push the tag: `git tag v0.1.0` and `git push origin v0.1.0` (`v0.1.0-rc1` matches `0.1.0rc1`).
3. The Release workflow fails if tag and version differ; otherwise it tests, builds, zips `dist\PuppetPresent\` and publishes a GitHub Release with generated notes (marked pre-release for rc/alpha/beta versions).

## Docs

* [Project brief](docs/brief.md) — vision, interaction model, milestones, open questions
* [User review](docs/mid-phase-user-review.md) — recommended setup, system design, what each gesture does, limitations
* [Command reference](docs/puppetpresent_command_reference.md) — every argument, the map box, keys and recipes
* [M1 go/no-go](docs/m1-go-no-go.md) — can MediaPipe track the puppet pose? Test protocol and results
* [M2 gesture engine](docs/m2-gesture-engine.md) — activation, click/drag and smoothing rules, and how the thresholds were chosen
* [M3 mouse control](docs/m3-mouse-control.md) — SendInput backend, sticky click, safety, tuning numbers and the manual checklist

## License

This project is licensed under the [MIT License](LICENSE).
