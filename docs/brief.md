# PuppetPresent — Project Brief

*Drafted 2026-12-01 from the planning conversation. Living document — update as decisions change.*

## 1. Vision

A Windows desktop app that turns a bare hand making a "talking puppet" shape into a mouse. Built for presenting and demoing from a relaxed, stepped-back position — the feel of a game controller or a conductor's baton, with a memorable puppet twist.

- **Type:** personal, solo, open-source portfolio project
- **Primary goal:** learning, with guidance from Claude Code
- **Showcase:** public GitHub repo + demo video
- **Timeline:** aim to finish within winter break (no hard deadline)
- **Dev-cycle extras wanted:** CI/CD, documentation, tests

## 2. Core interaction model

### Activation (the "safety")

*Decided in M2 — see [m2-gesture-engine.md](m2-gesture-engine.md).* Tracking turns on when a hand is detected with index–pinky (the top 4 fingers) held together for 150 ms **and the mouth closed**, so activating never clicks. "Pointed at the camera" was dropped: M1 found no reliable way to measure it (finding 5 in [m1-go-no-go.md](m1-go-no-go.md)).

It turns off when the fingers are spread apart for 300 ms (spread > 0.28, or > 0.50 while the button is held — M3) or the hand is lost, badly tracked or lying flat (e.g. on the real mouse) for 300 ms → cursor freezes and any held button is released. **Spreading the four fingers is the universal "stop"** — merely loosening them reads too close to the puppet pose (finger spread overlaps frame by frame, M1 finding 3), which is why activation uses hysteresis plus hold times.

### Gestures (v1)

| Gesture | Action |
| --- | --- |
| Move puppet around the frame | Move cursor (absolute / touchscreen-style mapping by default) |
| Open mouth (thumb drops from fingers) | Mouse button **down** |
| Close mouth | Mouse button **up** → open + move + close = drag |
| Two quick mouth openings | Double-click |
| Quick flick left / right | Previous / next slide (arrow keys) |
| Head tilt / flick up–down | Smooth scroll (see open question on scrolling) |

### Cursor modes (user setting)

- **Touchscreen (default):** hand position in frame maps to screen position
- **Joystick (toggle):** offset from center sets cursor velocity
- **Mixed (toggle):** position for coarse moves, tilt for fine adjustment

### Presentation mode

Optional toggle, and possibly auto-enabled when PowerPoint is the foreground window (feasible on Windows by checking the foreground process). Exact behavior TBD.

## 3. Calibration & profiles

- Modeled on Touch ID enrollment: a fresh install has no profiles; each user/hand is enrolled
- Enrollment: user points the puppet at the camera, then "talks" for a few seconds
- Calibration records which hand is the puppet (left/right handled automatically). Store whatever handedness label MediaPipe reports during enrollment and match that raw label at runtime, so it keeps working with cameras that already mirror the image (OBS, Windows camera effects). MediaPipe names the opposite hand on mirrored frames (M1 finding 6); the preview swaps the label for display only. **The label also flips when the hand is turned around** (palm up), see the decision log (2026-12-01): matching it still rejects the enrolled hand turned over and the other hand held normally, but the *other* hand turned over looks exactly like the enrolled one, so M5 also needs to stay locked to the hand that switched on (track it by position, as the two-hand demo does).
- **Stretch:** train a small per-user gesture classifier on the 21 hand landmarks during enrollment, locally, in seconds (TensorFlow/Keras or similar) — to be workshopped during planning

## 4. Customization

In priority order:

1. **Gesture → action remapping** — the guiding principle, like Windows trackpad gestures
2. **Handedness** — handled by calibration
3. **Sensitivity & smoothing** — key to the feel
4. **Per-user profiles**
5. **Scroll step / speed** — decide after a working demo

## 5. Proposed tech stack (to be confirmed)

| Concern | Candidate |
| --- | --- |
| Language | Python |
| Camera frames, drawing | OpenCV |
| Hand landmarks | MediaPipe Tasks — Hand Landmarker (21 points/hand) |
| Jitter smoothing | One Euro filter (standard for pointer smoothing) |
| Mouse/keyboard injection | Win32 `SendInput` (via ctypes or pywin32) — lower latency than PyAutoGUI |
| UI | Leaning PySide6 (Qt); compare alternatives before committing |
| Per-user ML (stretch) | TensorFlow/Keras or scikit-learn on landmark vectors |
| Packaging | PyInstaller → Windows .exe |
| Quality | ruff (lint/format), pytest, pre-commit |
| CI/CD | GitHub Actions: lint + test on push; build .exe and attach to a release on version tags |
| Docs | README + docs folder (possibly MkDocs), architecture notes, changelog |

## 6. Risks & mitigations

| Risk | Mitigation |
| --- | --- |
| Facing-the-camera pose is the hardest angle for hand tracking (fingers hide each other; mouth opening is in the depth direction) | **Retired in M1:** 100% detection and clean mouth open/closed separation at 0°; the 45° fallback is not needed |
| Hand is small in frame at distance (720p laptop camera) | **Retired in M1:** 100% detection out to 2 m (palm 32 px); crop/zoom around the hand is not needed for v1 |
| Scroll tilt also shifts hand position → cursor drift | Design scroll as a flick with inertia, or as a distinct state; prototype both |
| Accidental clicks | Hysteresis (separate open/close thresholds), debounce timing |
| Simulated input can't reach apps running as administrator (Windows UIPI) | Document; optional "run as administrator" |
| Packaging MediaPipe with PyInstaller needs extra setup | Set up packaging early in CI, not at the end — first smoke build of the M1 preview script |

## 7. Milestones (draft, about 1 week each, flexible)

- **M0 — Setup:** repo, virtual environment, project layout, ruff/pytest/pre-commit, first GitHub Actions workflow
- **M1 — Go/no-go:** script that previews the webcam with the hand skeleton drawn; test the puppet pose at several angles and distances; PyInstaller smoke build of that script
- **M2 — Gesture engine:** activation detection, mouth open/close with hysteresis, smoothing; unit tests on recorded landmark data
- **M3 — Mouse control:** Win32 `SendInput` move/press/release, drag, double-click, release-on-deactivate safety
- **M4 — Navigation:** slide flicks, scrolling prototype, presentation mode
- **M5 — Calibration & profiles:** enrollment flow, saved profiles, optional ML classifier; dynamic map box centred on the user's resting hand (M3 idea); reject an upside-down puppet (palm facing up for the enrolled hand — see the decision log, 2026-12-01)
- **M6 — UI:** docked app with live skeleton preview, collapsible settings panels, gesture remapping; move and resize the blue map box on the preview with the mouse, like a window, before going live (M3 idea; M3 has `--map-x`/`--map-y`/`--gain`)
- **M7 — Ship:** .exe release through CI, docs, demo video; Microsoft Store as an MSIX, with the GitHub zip alongside (four packaging issues to check: recordings folder, bundled model, runFullTrust, webcam — see the decision log, 2026-12-01)

## 8. Deferred (v2+)

- Right-click and zoom (Ctrl + scroll), possibly via the other hand as a modifier
- Dynamic hand switching
- macOS / mobile ports

## 9. Open questions

- Scrolling: flick-with-inertia vs continuous tilt; how to avoid cursor drift
- Presentation mode: exact behavior; auto-detect PowerPoint?
- UI toolkit comparison and final layout (video-call style with collapsible settings)
- Whether, and how, to include the per-user ML classifier
- Realistic working distance and camera requirements — M1: hands *detected* to 2 m on a 720p laptop webcam at 30 fps; M3: reliable *control* only at ~1 m (1.5 m flickers when tilted up, 2 m drops drags)
- ~~Is "pointed at the camera" needed for activation?~~ No — dropped in M2.
- Do drags survive wide mouth openings, and do clicks drift? Check in M3 (see "Watch in M3" in [m2-gesture-engine.md](m2-gesture-engine.md)).

## Decision log

- 2026-12-01 — MIT license; plain `venv` + `pip` (no uv); Python 3.12; CI runs on `windows-latest`; `src/` layout.
- 2026-12-01 — M1 go/no-go: **GO with the facing-camera (0°) pose.** 100% detection to 2 m on a 720p laptop webcam; mouth open/closed separates cleanly. Webcam capture uses the default MSMF backend (DirectShow capped it at 10 fps). The 3D "pointing" angle is unreliable — revisit the "pointed at camera" activation condition in M2. See [m1-go-no-go.md](m1-go-no-go.md).
- 2026-12-01 — After M1 review: activation condition 1 under review (lean: hand detected + fingers together); finger "together" needs hysteresis + time debounce; crop/zoom fallback dropped for v1; calibration stores MediaPipe's raw handedness label. Model pinned to hand_landmarker v1 (SHA-256 checked), downloaded to `%LOCALAPPDATA%\PuppetPresent\`.
- 2026-12-01 — M2 gesture engine: activation = hand + fingers together (< 0.24 for 150 ms) + mouth closed; off = spread > 0.32 for 300 ms or hand lost 300 ms; stop gesture is *spread* (not relax) the fingers; mouth open > 0.9 / closed < 0.5; cursor = wrist + knuckles, One Euro filtered. "Pointed at the camera" dropped. Double-click left to Windows.
- 2026-12-01 — M3 real mouse control ([m3-mouse-control.md](m3-mouse-control.md)): `preview --live` drives SendInput (absolute, virtual desktop, per-monitor DPI aware). Cursor anchor = wrist (40% less click drift). Map box 0.40–0.75 × 0.30–0.65 (small, right-hand side, tuned live). Sticky click with breakout 0.018 of frame width and the double-click window. Off threshold 0.28 (0.50 while pressed; with the mouth open a spread palm can read like an open puppet, so closing the mouth/hotkey are the reliable releases — per-user calibration in M5); tracking-quality gate (confidence < 0.85 or mouth > 2.0 = no hand). Pause hotkey Ctrl+Alt+Shift+P. v1 range is ~1 m; 2 m dropped. Manual checklist passes at 1 m, 100% and 150%.
- 2026-12-01 — After the M3 review: the higher spread bar while dragging (0.50) is intended, so drags are harder to end by accident; ignoring spread while pressed was rejected. Palm rotation 0°→45° barely changes spread (world landmarks are 3D), so no knuckle-width normalization. `--gain` sets cursor speed (1.5 feels good to the owner). A hand lying flat (upright < 20°) counts as "no hand": reaching for the real mouse mid-drag held the button, and the wrist stays inside the map box there, so a leave-the-box rule wouldn't catch it.
- 2026-12-01 — Packaging, part A (before M4): `puppetpresent` console command (`pipx install git+…` for developers); pushing a `v*` tag builds the PyInstaller `--onedir` bundle and attaches `PuppetPresent-<version>-win64.zip` to a GitHub Release. `pyproject.toml` version is the source of truth and the tag must match (PEP 440, so `v0.0.2-rc1` = `0.0.2rc1`). One build script (`scripts/build-exe.ps1`) for CI and release. Rejected: `--onefile` (unpacks every launch, more antivirus flags), MSIX (needs signing), Nuitka (only if the trimmed bundle is still too big). M7: Inno Setup per-user installer, trim the ~320 MB bundle, optional code signing and winget.
- 2026-12-01 — Upside-down puppet (thumb on top) should **not** activate: presenters gesture palm-up a lot, one orientation is easier to explain, and it keeps the pose free for a remappable gesture (M6). Today it is only rejected when it also lies flat (resting on an armrest: upright −3 to −17°, below the 20° gate); raised in the air it activated 4 times in a test take. The palm direction separates it (for the owner's right hand: palm always faces down in every puppet take, up when upside down), but an upside-down right hand reads like a normal left hand, and MediaPipe's per-frame left/right label flips exactly then. So the rule needs the enrolled puppet hand: M5. Same take: holding the puppet tilted down like a mouse (upright 1–14°) switches off by design (the reach-for-mouse rule); lowering the gate to ~10° would break the reach case, so 20° stays.
- 2026-12-01 — MediaPipe's left/right label flips when the hand is turned around. In every recording with a normal puppet (≈3,000 frames, M1 and M3, both hands) it never flipped; in the turning takes it flipped only on palm-up frames (palm direction +0.45 to +0.89, where a normal right-hand puppet reads −0.7 to +0.1). A palm-up right hand is the mirror image of a palm-down left hand, and the camera sees the two alike, so the label and the palm direction carry the same information. Nothing uses the label today (engine: no; preview and two-hand demo: display only). For M5: enrolled label + palm direction reject the enrolled hand turned over and the other hand held normally; only the other hand turned over slips through, which needs staying locked to the hand that switched on.
- 2026-12-01 — Microsoft Store for M7 (owner: "sounds good for this project"). Pre-releases stay unsigned; SmartScreen shows "Unknown publisher" and the README says to click More info → Run anyway. Signing alone does not remove the warning (reputation builds per certificate; EV no longer skips it since 2024). The Store hosts and signs MSIX packages for free, so no warning and the owner's account name as publisher; a plain EXE/MSI submission would still need our own signature, so MSIX it is. This revises "MSIX (needs signing)" in the part A entry. Keep the GitHub zip release alongside the Store listing. Checked 2026-12-01: individual Store developer accounts are free, identity verified with a government ID and a selfie ([account](https://learn.microsoft.com/en-us/windows/apps/publish/partner-center/partner-center-developer-account), [free registration](https://blogs.windows.com/windowsdeveloper/2025/09/10/free-developer-registration-for-individual-developers-on-microsoft-store/)). Fallback signing: Azure Trusted Signing, now [Artifact Signing](https://azure.microsoft.com/en-us/products/artifact-signing/), USD 9.99/month for up to 5,000 signatures, public-trust certificates for individuals only in the USA and Canada. To check in M7: (1) recordings go to `recordings/` relative to the working directory (`RECORDINGS_DIR` in preview.py), which may be the read-only install folder (WindowsApps): move them to a user folder such as `Documents/PuppetPresent/recordings` and make the path configurable (cheap, any time before M7); (2) the model is downloaded to %LOCALAPPDATA%, which packaged apps silently redirect into private storage deleted on uninstall: the MSIX build ships the model inside the package (SHA-checked at build time) and skips the download, so it needs no internet capability; zip/pipx builds keep the download; (3) the PyInstaller folder needs the restricted runFullTrust capability, justified for Store review as "moves the mouse and sends keys system-wide via SendInput"; SendInput and RegisterHotKey behave as in the zip build, including the UIPI limit (no input into windows running as administrator); (4) declare the `webcam` device capability; packaged apps appear under Settings → Privacy & security → Camera, so add that toggle to the troubleshooting docs next to the privacy policy (video never leaves the PC).
