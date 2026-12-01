"""M1 go/no-go tool: webcam preview with the hand skeleton and puppet-pose readouts.

Run:  python -m puppetpresent.preview          (q / Esc quits, r toggles recording)
      python -m puppetpresent.preview --check  (load the model, detect on a blank frame, exit)
"""

import argparse
import json
import math
import sys
import time
import urllib.request
from collections import deque
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision
from mediapipe.tasks.python.vision import drawing_styles, drawing_utils

MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task"
)
# Next to this file both from source and inside a PyInstaller bundle (see docs/m1-go-no-go.md).
MODEL_PATH = Path(__file__).with_name("hand_landmarker.task")
RECORDINGS_DIR = Path("recordings")
WINDOW = "PuppetPresent - M1 preview"

# MediaPipe hand landmark indices
WRIST, THUMB_TIP, MIDDLE_MCP = 0, 4, 9
INDEX_TIP, MIDDLE_TIP, RING_TIP, PINKY_TIP = 8, 12, 16, 20


def pose_metrics(pts: list[tuple[float, float, float]]) -> dict[str, float]:
    """Puppet-pose numbers from 21 world landmarks (metres, camera-aligned axes).

    mouth:     thumb tip to the index/middle fingertips, in palm lengths (0 = closed)
    spread:    mean gap between neighbouring fingertips, in palm lengths (small = together)
    point_deg: angle between the wrist->middle-knuckle direction and the line to the camera
               (0 = pointing straight at the camera, 90 = sideways)
    """
    palm = math.dist(pts[WRIST], pts[MIDDLE_MCP])
    jaw = tuple((a + b) / 2 for a, b in zip(pts[INDEX_TIP], pts[MIDDLE_TIP], strict=True))
    tips = [pts[i] for i in (INDEX_TIP, MIDDLE_TIP, RING_TIP, PINKY_TIP)]
    gaps = [math.dist(a, b) for a, b in zip(tips, tips[1:], strict=False)]
    # MediaPipe z is smaller when closer to the camera, so "towards camera" is -z.
    dz = pts[MIDDLE_MCP][2] - pts[WRIST][2]
    cos_to_camera = max(-1.0, min(1.0, -dz / palm))
    return {
        "mouth": math.dist(pts[THUMB_TIP], jaw) / palm,
        "spread": sum(gaps) / len(gaps) / palm,
        "point_deg": math.degrees(math.acos(cos_to_camera)),
    }


def ensure_model() -> bytes:
    if not MODEL_PATH.exists():
        print(f"Downloading hand landmarker model to {MODEL_PATH} ...")
        tmp = MODEL_PATH.with_suffix(".part")
        urllib.request.urlretrieve(MODEL_URL, tmp)
        tmp.replace(MODEL_PATH)
    # Buffer instead of path: MediaPipe's native loader can fail on non-ASCII Windows paths.
    return MODEL_PATH.read_bytes()


def make_landmarker(min_detection: float) -> vision.HandLandmarker:
    return vision.HandLandmarker.create_from_options(
        vision.HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_buffer=ensure_model()),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=1,
            min_hand_detection_confidence=min_detection,
            min_hand_presence_confidence=min_detection,
        )
    )


def self_check() -> int:
    with make_landmarker(0.5) as landmarker:
        blank = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.zeros((480, 640, 3), np.uint8))
        result = landmarker.detect_for_video(blank, 0)
    assert result.hand_landmarks == [], "found a hand in a blank frame"
    print("check ok")
    return 0


def put_lines(frame: np.ndarray, lines: list[str]) -> None:
    for i, text in enumerate(lines):
        y = 28 + i * 26
        cv2.putText(frame, text, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 4)
        cv2.putText(frame, text, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 1)


def run(camera: int, width: int, height: int, min_detection: float) -> int:
    # DirectShow opens much faster than the default MSMF backend on most Windows webcams.
    cap = cv2.VideoCapture(camera, cv2.CAP_DSHOW)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
    if not cap.isOpened():
        print(f"Could not open camera {camera}. Try --camera 1.", file=sys.stderr)
        return 1

    hits: deque[bool] = deque(maxlen=60)
    fps, last_t, last_ts = 0.0, time.perf_counter(), -1
    recording = None

    with make_landmarker(min_detection) as landmarker:
        while True:
            ok, frame = cap.read()
            if not ok:
                print("Camera stopped delivering frames.", file=sys.stderr)
                break
            # Mirror first: MediaPipe's handedness labels assume a selfie (mirrored) image.
            frame = cv2.flip(frame, 1)
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            # detect_for_video needs strictly increasing timestamps.
            last_ts = max(last_ts + 1, time.monotonic_ns() // 1_000_000)
            result = landmarker.detect_for_video(
                mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), last_ts
            )

            now = time.perf_counter()
            fps = 0.9 * fps + 0.1 / max(now - last_t, 1e-6)
            last_t = now
            found = bool(result.hand_landmarks)
            hits.append(found)

            h, w = frame.shape[:2]
            lines = [
                f"{fps:4.1f} fps  {w}x{h}  detected {100 * sum(hits) / len(hits):3.0f}%"
                f" (last {len(hits)})"
            ]
            if found:
                hand, world = result.hand_landmarks[0], result.hand_world_landmarks[0]
                side = result.handedness[0][0]
                drawing_utils.draw_landmarks(
                    frame,
                    hand,
                    vision.HandLandmarksConnections.HAND_CONNECTIONS,
                    drawing_styles.get_default_hand_landmarks_style(),
                    drawing_styles.get_default_hand_connections_style(),
                )
                m = pose_metrics([(p.x, p.y, p.z) for p in world])
                palm_px = math.dist(
                    (hand[WRIST].x * w, hand[WRIST].y * h),
                    (hand[MIDDLE_MCP].x * w, hand[MIDDLE_MCP].y * h),
                )
                lines += [
                    f"{side.category_name} hand ({side.score:.2f})  palm {palm_px:.0f}px",
                    f"mouth {m['mouth']:.2f}  spread {m['spread']:.2f}"
                    f"  point {m['point_deg']:.0f} deg",
                ]
                if recording:
                    recording.write(
                        json.dumps(
                            {
                                "t_ms": last_ts,
                                "hand": side.category_name,
                                "score": round(side.score, 3),
                                "image": [
                                    [round(p.x, 4), round(p.y, 4), round(p.z, 4)] for p in hand
                                ],
                                "world": [
                                    [round(p.x, 5), round(p.y, 5), round(p.z, 5)] for p in world
                                ],
                            }
                        )
                        + "\n"
                    )
            if recording:
                lines.append(f"REC {recording.name}")
            put_lines(frame, lines)
            cv2.imshow(WINDOW, frame)

            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), 27) or cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
                break
            if key == ord("r"):
                if recording:
                    recording.close()
                    print(f"Saved {recording.name}")
                    recording = None
                else:
                    RECORDINGS_DIR.mkdir(exist_ok=True)
                    path = RECORDINGS_DIR / time.strftime("%Y%m%d-%H%M%S.jsonl")
                    recording = path.open("w", encoding="utf-8")

    if recording:
        recording.close()
        print(f"Saved {recording.name}")
    cap.release()
    cv2.destroyAllWindows()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--camera", type=int, default=0, help="camera index (default 0)")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument(
        "--min-detection", type=float, default=0.5, help="detection/presence confidence 0-1"
    )
    parser.add_argument("--check", action="store_true", help="self-test without a camera")
    args = parser.parse_args()
    if args.check:
        return self_check()
    return run(args.camera, args.width, args.height, args.min_detection)


if __name__ == "__main__":
    sys.exit(main())
