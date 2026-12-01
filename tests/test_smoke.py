import cv2
import mediapipe

import puppetpresent


def test_package_installed():
    assert puppetpresent.__version__ == "0.0.1"


def test_vision_dependencies_import():
    # Catches broken wheels (e.g. no mediapipe build for this Python) before M1 needs them.
    assert cv2.__version__
    assert mediapipe.__version__
