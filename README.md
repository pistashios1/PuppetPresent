# PuppetPresent

Turn your hand into a talking puppet — and the puppet into a mouse.

PuppetPresent is a Windows desktop app that tracks a bare hand held in a "talking puppet" shape through your webcam and uses it to drive the cursor: move the puppet to move the pointer, open its mouth to click, flick to change slides. Built for presenting from a relaxed, stepped-back position.

> **Status:** early development (M0 — project setup). Nothing usable yet.

## Development setup

Requires Windows and Python 3.12.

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

## License

[MIT](LICENSE)
