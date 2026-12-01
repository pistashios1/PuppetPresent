# PuppetPresent

Turn your hand into a talking puppet — and the puppet into a mouse.

PuppetPresent is a Windows desktop app that tracks a bare hand held in a "talking puppet" shape through your webcam and uses it to drive the cursor: move the puppet to move the pointer, open its mouth to click, flick to change slides. Built for presenting from a relaxed, stepped-back position.

> **Status:** early development. M2 gesture engine done (activation, click/drag, smoothing — shown live in the preview); next is M3, real mouse control. Not usable as a mouse yet.

Try the hand-tracking preview: `python -m puppetpresent.preview` (see [M1 go/no-go](docs/m1-go-no-go.md)).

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

## License

[MIT](LICENSE)
