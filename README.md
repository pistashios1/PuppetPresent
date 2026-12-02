# PuppetPresent

Turn your hand into a talking puppet — and the puppet into a mouse.

PuppetPresent is a Windows desktop app that tracks a bare hand held in a "talking puppet" shape through your webcam and uses it to drive the cursor: move the puppet to move the pointer, open its mouth to click, flick to change slides. Built for presenting from a relaxed, stepped-back position.

> **Status:** early development. M3 done: the puppet drives the real mouse at about 1 m (click, double-click, drag). Next is M4: slide flicks and scrolling.

## Download (Windows, no Python needed)

1. Get the latest `PuppetPresent-<version>-win64.zip` from [Releases](https://github.com/pistashios1/PuppetPresent/releases) and unzip it anywhere.
2. Double-click **`PuppetPresent - mouse control.cmd`** in the unzipped folder. `PuppetPresent.exe` on its own only shows the tracking; from a terminal, `.\PuppetPresent.exe --live` (plus any option below) controls the mouse.
3. **"Windows protected your PC"**: click **More info → Run anyway**. The exe isn't code-signed yet, so SmartScreen doesn't know it.

The folder is about 320 MB (MediaPipe); a smaller build and an installer are planned for M7.

## Try it

With the download, use the `.cmd` above. After a [developer install](#development-setup):

```powershell
puppetpresent --live
```

(`python -m puppetpresent.preview --live` does the same.) The tips below apply either way.

- Make the puppet (four fingers together, thumb below) inside the blue box on the preview, mouth closed: a green border means it controls the mouse.
- Open the mouth to press, close it to release; open, move and close to drag; two quick flaps to double-click.
- **Stop:** drop your hand flat (e.g. back onto the real mouse), spread your fingers, or press **Ctrl+Alt+Shift+P** to pause/resume. Quit with **q** in the preview window.
- Works best at about 1 m from a laptop webcam. Left-handed: add `--map-x 0.25,0.6`. Cursor too slow or too fast: `--gain 1.5` (bigger = less hand movement per screen). Hand resting low on an armrest: `--right`.
- Windows won't let it control windows running as administrator unless PuppetPresent runs as administrator too.

Without `--live` the preview only shows the tracking and never touches the mouse.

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

- [Project brief](docs/brief.md) — vision, interaction model, milestones, open questions
- [M1 go/no-go](docs/m1-go-no-go.md) — can MediaPipe track the puppet pose? Test protocol and results
- [M2 gesture engine](docs/m2-gesture-engine.md) — activation, click/drag and smoothing rules, and how the thresholds were chosen
- [M3 mouse control](docs/m3-mouse-control.md) — SendInput backend, sticky click, safety, tuning numbers and the manual checklist

## License

[MIT](LICENSE)
