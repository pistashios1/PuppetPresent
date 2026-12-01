# Builds dist\PuppetPresent\ (PyInstaller --onedir) with the pinned hand model inside, then checks it.
# Shared by CI (package-smoke) and the release workflow so the two builds can't drift apart.
# Run from the repo root with the dev install active: ./scripts/build-exe.ps1
$ErrorActionPreference = "Stop"
$PSNativeCommandUseErrorActionPreference = $true # a failing python/pyinstaller/exe stops the script

python -m puppetpresent.preview --check # downloads and verifies the model if it isn't cached yet
pyinstaller --noconfirm --onedir --name PuppetPresent `
    --add-data "$env:LOCALAPPDATA\PuppetPresent\hand_landmarker.task;." `
    --collect-all mediapipe src/puppetpresent/preview.py

# The exe quietly falls back to downloading the model, so --check alone can't prove it's bundled.
if (-not (Test-Path dist/PuppetPresent/_internal/hand_landmarker.task)) {
    throw "hand_landmarker.task is missing from the bundle"
}
dist/PuppetPresent/PuppetPresent.exe --check

# Double-clicking the exe only shows the tracking; this starts it with mouse control.
Copy-Item "scripts/PuppetPresent - mouse control.cmd" dist/PuppetPresent/
