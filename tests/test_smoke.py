import cv2
import mediapipe

import puppetpresent


def test_package_installed():
    # Don't hard-code the version: this would fail on every release bump.
    assert isinstance(puppetpresent.__version__, str)
    assert puppetpresent.__version__


def test_vision_dependencies_import():
    # Catches broken wheels (e.g. no mediapipe build for this Python) before M1 needs them.
    assert cv2.__version__
    assert mediapipe.__version__
