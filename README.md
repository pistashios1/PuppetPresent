# PuppetPresent

Turn your hand into a talking puppet — and the puppet into a mouse.

PuppetPresent is a Windows desktop app that tracks a bare hand held in a "talking puppet" shape through your webcam and uses it to drive the cursor: move the puppet to move the pointer, open its mouth to click, flick to change slides. Built for presenting from a relaxed, stepped-back position.

> **Status:** early development. M3 done: the puppet drives the real mouse at about 1 m (click, double-click, drag). Next is M4: slide flicks and scrolling.

## Try it (Windows)

```powershell
python -m puppetpresent.preview --live
```

- Make the puppet (four fingers together, thumb below) inside the blue box on the preview, mouth closed: a green border means it controls the mouse.
- Open the mouth to press, close it to release; open, move and close to drag; two quick flaps to double-click.
- **Stop:** drop your hand flat (e.g. back onto the real mouse), spread your fingers, or press **Ctrl+Alt+Shift+P** to pause/resume. Quit with **q** in the preview window.
- Works best at about 1 m from a laptop webcam. Left-handed: add `--map-x 0.25,0.6`. Cursor too slow or too fast: `--gain 1.5` (bigger = less hand movement per screen).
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

Run the checks:

```powershell
ruff check .
ruff format --check .
pytest
```

## Docs

- [Project brief](docs/brief.md) — vision, interaction model, milestones, open questions
- [M1 go/no-go](docs/m1-go-no-go.md) — can MediaPipe track the puppet pose? Test protocol and results
- [M2 gesture engine](docs/m2-gesture-engine.md) — activation, click/drag and smoothing rules, and how the thresholds were chosen
- [M3 mouse control](docs/m3-mouse-control.md) — SendInput backend, sticky click, safety, tuning numbers and the manual checklist

## License

[MIT](LICENSE)
