"""PuppetPresent: webcam hand-puppet preview; with --live the puppet drives the mouse.

Run:  python -m puppetpresent.preview          (q / Esc quits, r starts the next guided take)
      python -m puppetpresent.preview --live   (drive the real mouse; Ctrl+Alt+Shift+P pauses)
      python -m puppetpresent.preview --check  (load the model, detect on a blank frame, exit)
"""

import argparse
import atexit
import hashlib
import json
import math
import os
import sys
import time
import urllib.request
from collections import deque
from contextlib import contextmanager
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision
from mediapipe.tasks.python.vision import drawing_styles, drawing_utils
from mediapipe.tasks.python.vision.hand_landmarker import HandLandmarker

from puppetpresent import mouse
from puppetpresent.gestures import MIDDLE_MCP, WRIST, GestureEngine, Params, pose_metrics
from puppetpresent.pointer import Pointer

MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
)
MODEL_SHA256 = "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1"
# Looked up first: the PyInstaller bundle puts the model next to this file (--add-data ...;.).
BUNDLED_MODEL = Path(__file__).with_name("hand_landmarker.task")
# Downloaded here: next to the code is not writable once installed (e.g. Program Files).
CACHED_MODEL = (
    Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".cache")
    / "PuppetPresent"
    / "hand_landmarker.task"
)
RECORDINGS_DIR = Path("recordings")
WINDOW = "PuppetPresent - M1 preview"
SWAP_HAND = {"Left": "Right", "Right": "Left"}

# Guided takes for the M1 protocol (docs/m1-go-no-go.md). Each is saved as recordings/<name>.jsonl.
TAKES = [
    ("0deg-0.5m", "point at camera, 0.5 m"),
    ("0deg-1m", "point at camera, 1 m"),
    ("0deg-1.5m", "point at camera, 1.5 m"),
    ("0deg-2m", "point at camera, 2 m"),
    ("45deg-1m", "~45 deg conductor angle, 1 m"),
    ("45deg-1.5m", "~45 deg conductor angle, 1.5 m"),
    ("relaxed-1m", "fingers relaxed and apart the whole take, 1 m"),
    ("other-hand-1m", "OTHER hand, point at camera, 1 m"),
]
# "get ready" gives time to walk into position and is not recorded.
PHASES = [("get ready", 6), ("closed", 4), ("open", 4), ("talk", 6)]
PHASE_COLORS = {
    "get ready": (0, 220, 255),
    "closed": (80, 220, 80),
    "open": (60, 60, 255),
    "talk": (255, 160, 60),
}


def download_model(dest: Path) -> None:
    """Stream MODEL_URL to `dest`, verifying its SHA-256; leaves no partial file on failure."""
    print(f"Downloading hand landmarker model to {dest} ...", flush=True)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    digest = hashlib.sha256()
    try:
        with urllib.request.urlopen(MODEL_URL, timeout=30) as response, tmp.open("wb") as out:
            while chunk := response.read(1 << 16):
                digest.update(chunk)
                out.write(chunk)
        if digest.hexdigest() != MODEL_SHA256:
            raise RuntimeError(f"model checksum mismatch: got {digest.hexdigest()}")
        tmp.replace(dest)
    finally:
        tmp.unlink(missing_ok=True)


def ensure_model() -> bytes:
    for path in (BUNDLED_MODEL, CACHED_MODEL):
        if path.exists():
            data = path.read_bytes()
            if hashlib.sha256(data).hexdigest() == MODEL_SHA256:
                # Buffer, not path: MediaPipe's native loader can fail on non-ASCII Windows paths.
                return data
            print(f"Ignoring {path}: not the pinned model version", file=sys.stderr)
    download_model(CACHED_MODEL)
    return CACHED_MODEL.read_bytes()


def make_landmarker(min_detection: float) -> HandLandmarker:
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
    # Not an assert: Python skips those under -O.
    if result.hand_landmarks:
        print("check FAILED: found a hand in a blank frame", file=sys.stderr)
        return 1
    print("check ok")
    return 0


def put_lines(frame: np.ndarray, lines: list[str]) -> None:
    for i, text in enumerate(lines):
        y = 28 + i * 26
        cv2.putText(frame, text, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 4)
        cv2.putText(frame, text, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 1)


def phase_at(elapsed: float) -> tuple[str, float] | None:
    """Which take phase `elapsed` seconds falls in, and seconds left in it; None once done."""
    for name, seconds in PHASES:
        if elapsed < seconds:
            return name, seconds - elapsed
        elapsed -= seconds
    return None


def put_big(frame: np.ndarray, text: str, color: tuple[int, int, int]) -> None:
    # Readable from 2 m away on a laptop screen.
    font, scale, thick = cv2.FONT_HERSHEY_DUPLEX, 2.5, 5
    (tw, th), _ = cv2.getTextSize(text, font, scale, thick)
    org = ((frame.shape[1] - tw) // 2, frame.shape[0] - th - 30)
    cv2.putText(frame, text, org, font, scale, (0, 0, 0), thick + 6)
    cv2.putText(frame, text, org, font, scale, color, thick)


def xyz(points, digits: int) -> list[list[float]]:
    return [[round(p.x, digits), round(p.y, digits), round(p.z, digits)] for p in points]


@contextmanager
def live_pointer(params: Params, live: bool, hotkey: str):
    """Yields a Pointer driving the real mouse (or None without --live); always releases."""
    if not live:
        yield None
        return
    if sys.platform != "win32":
        raise SystemExit("--live sends Windows mouse input; it only works on Windows.")
    mouse.make_dpi_aware()
    pointer = Pointer(mouse.Win32Mouse(), mouse.primary_monitor(), params, mouse.double_click_ms())

    def toggle_pause() -> None:
        pointer.paused = not pointer.paused
        if pointer.paused:
            pointer.mouse.release()  # right away, in case the camera loop is stuck
        print("paused" if pointer.paused else "resumed", flush=True)

    keys = mouse.PauseHotkey(hotkey, toggle_pause)
    if not keys.start():
        print(f"Could not register {hotkey} (in use?); pause with q instead.", file=sys.stderr)
    atexit.register(pointer.mouse.release)
    try:
        yield pointer
    finally:
        pointer.release()
        keys.stop()


def run(
    camera: int,
    width: int,
    height: int,
    min_detection: float,
    live: bool,
    hotkey: str,
    params: Params,
) -> int:
    # Default backend (MSMF on Windows): DirectShow capped the dev laptop's webcam at 10 fps
    # at 720p (YUY2 only), MSMF gives 30 fps. See docs/m1-go-no-go.md.
    cap = cv2.VideoCapture(camera)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
    if not cap.isOpened():
        print(f"Could not open camera {camera}. Try --camera 1.", file=sys.stderr)
        return 1

    hits: deque[bool] = deque(maxlen=60)
    fps, last_t, last_ts = 0.0, time.perf_counter(), -1
    take_idx, take_start, recording = 0, 0.0, None
    engine = GestureEngine(params)

    with (
        make_landmarker(min_detection) as landmarker,
        live_pointer(engine.p, live, hotkey) as pointer,
    ):
        while True:
            ok, frame = cap.read()
            if not ok:
                print("Camera stopped delivering frames.", file=sys.stderr)
                break
            # Mirror for a natural selfie view (and touchscreen-style cursor mapping later).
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
            phase = phase_at(now - take_start) if recording else None
            if recording and phase is None:
                recording.close()
                print(f"Saved {recording.name}", flush=True)
                recording, take_idx = None, min(take_idx + 1, len(TAKES))
            row: dict = {"t_ms": last_ts, "w": w, "h": h, "hand": None}
            if phase:
                row["phase"] = phase[0]

            world_pts = image_pts = None
            score = 1.0
            if found:
                hand, world = result.hand_landmarks[0], result.hand_world_landmarks[0]
                side = result.handedness[0][0]
                # On our mirrored frames MediaPipe 1.x reports the opposite hand (M1: a right
                # hand came back "Left" in every frame), so flip it to the person's real hand.
                side_name = SWAP_HAND[side.category_name]
                score = side.score
                drawing_utils.draw_landmarks(
                    frame,
                    hand,
                    vision.HandLandmarksConnections.HAND_CONNECTIONS,
                    drawing_styles.get_default_hand_landmarks_style(),
                    drawing_styles.get_default_hand_connections_style(),
                )
                world_pts = [(p.x, p.y, p.z) for p in world]
                image_pts = [(p.x, p.y, p.z) for p in hand]
                m = pose_metrics(world_pts)
                palm_px = math.dist(
                    (hand[WRIST].x * w, hand[WRIST].y * h),
                    (hand[MIDDLE_MCP].x * w, hand[MIDDLE_MCP].y * h),
                )
                lines += [
                    f"{side_name} hand ({side.score:.2f})  palm {palm_px:.0f}px",
                    f"mouth {m['mouth']:.2f}  spread {m['spread']:.2f}",
                    f"upright {m['upright']:.0f}  yaw {m['yaw']:.0f}  roll {m['roll']:.0f}",
                ]
                row.update(
                    hand=side_name,
                    score=round(side.score, 3),
                    image=xyz(hand, 4),
                    world=xyz(world, 5),
                )

            # Frames without a hand are recorded too, so detection rate can be measured.
            if recording and phase and phase[0] != "get ready":
                # Compact: a 14 s take at 30 fps must stay under pre-commit's 500 KB limit.
                recording.write(json.dumps(row, separators=(",", ":")) + "\n")

            out = engine.update(world_pts, image_pts, last_ts, score)
            for event in out.events:
                print(f"{last_ts} {event}", flush=True)
            if out.active:
                cv2.rectangle(frame, (0, 0), (w - 1, h - 1), (80, 220, 80), 8)
            # The part of the frame that covers the screen: no need to reach outside it.
            box = engine.p.map_x, engine.p.map_y
            cv2.rectangle(
                frame,
                (round(box[0][0] * w), round(box[1][0] * h)),
                (round(box[0][1] * w), round(box[1][1] * h)),
                (255, 200, 0),
                2,
            )
            bw, bh = round((box[0][1] - box[0][0]) * w), round((box[1][1] - box[1][0]) * h)
            cv2.putText(
                frame,
                f"{bw}x{bh} px",
                (round(box[0][0] * w) + 6, round(box[1][1] * h) - 8),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (255, 200, 0),
                2,
            )
            if out.cursor:
                dot = (round(out.cursor[0] * w), round(out.cursor[1] * h))
                if out.pressed:
                    cv2.circle(frame, dot, 16, (60, 60, 255), -1)
                cv2.circle(frame, dot, 16, (255, 255, 255), 3)
            lines.append(
                ("ACTIVE" if out.active else "idle") + ("  PRESSED" if out.pressed else "")
            )
            if out.rejected:
                lines.append("TRACKING POOR / HAND FLAT - hold the puppet upright")
            if pointer:
                state = pointer.update(out, last_ts)
                lines.append(
                    f"PAUSED - {hotkey} resumes" if pointer.paused else f"LIVE  pointer: {state}"
                )

            if phase:
                put_big(frame, f"{phase[0].upper()}  {phase[1]:.0f}", PHASE_COLORS[phase[0]])
            elif take_idx < len(TAKES):
                name, how = TAKES[take_idx]
                lines.append(f"r: take {take_idx + 1}/{len(TAKES)} {name} - {how}  (p: back)")
            else:
                lines.append("All takes done - q to quit (p: redo last)")
            put_lines(frame, lines)
            cv2.imshow(WINDOW, frame)

            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), 27) or cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
                break
            if key == ord("r") and not recording and take_idx < len(TAKES):
                RECORDINGS_DIR.mkdir(exist_ok=True)
                path = RECORDINGS_DIR / f"{TAKES[take_idx][0]}.jsonl"
                recording, take_start = path.open("w", encoding="utf-8"), now
            if key == ord("p") and not recording:
                take_idx = max(take_idx - 1, 0)

    if recording:
        recording.close()
        print(f"Incomplete take discarded: {recording.name}", flush=True)
        Path(recording.name).unlink()
    cap.release()
    cv2.destroyAllWindows()
    return 0


def span(text: str) -> tuple[float, float]:
    """'0.3,0.7' -> (0.3, 0.7), for argparse."""
    try:
        lo, hi = (float(v) for v in text.split(","))
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"expected two numbers like 0.3,0.7, got {text!r}"
        ) from None
    if not 0 <= lo < hi <= 1:
        raise argparse.ArgumentTypeError(f"need 0 <= start < end <= 1, got {text!r}")
    return lo, hi


def scale_box(box: tuple[float, float], gain: float) -> tuple[float, float]:
    """Shrink (gain > 1) or grow (gain < 1) a box span around its centre: gain 2 = cursor moves
    twice as far for the same hand movement."""
    if gain <= 0:
        raise ValueError(f"--gain must be above 0, got {gain}")
    centre, half = (box[0] + box[1]) / 2, (box[1] - box[0]) / 2 / gain
    lo, hi = centre - half, centre + half
    if lo < 0 or hi > 1:
        raise ValueError(f"--gain {gain} makes the box bigger than the camera frame")
    return lo, hi


# --right: right hand resting low (elbow on an armrest), owner's live-tested setup.
RIGHT_PRESET = {"map_x": (0.5, 0.85), "map_y": (0.5, 0.85), "gain": 2.0}
# --left: the same box mirrored left to right. Not live-tested yet.
LEFT_PRESET = {**RIGHT_PRESET, "map_x": (0.15, 0.5)}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse the command line; map_x/map_y come back with --right and --gain applied."""
    parser = argparse.ArgumentParser(description=(__doc__ or "PuppetPresent").splitlines()[0])
    parser.add_argument("--camera", type=int, default=0, help="camera index (default 0)")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument(
        "--min-detection", type=float, default=0.5, help="detection/presence confidence 0-1"
    )
    parser.add_argument("--check", action="store_true", help="self-test without a camera")
    parser.add_argument("--live", action="store_true", help="drive the real mouse (Windows)")
    parser.add_argument(
        "--hotkey", default="ctrl+alt+shift+p", help="pause/resume hotkey with --live"
    )
    defaults = Params()
    parser.add_argument(
        "--map-x",
        type=span,
        help="part of the frame width that covers the screen, e.g. 0.3,0.7 "
        f"(default {defaults.map_x[0]},{defaults.map_x[1]}; smaller = less reach)",
    )
    parser.add_argument(
        "--map-y",
        type=span,
        help=f"same for height (default {defaults.map_y[0]},{defaults.map_y[1]})",
    )
    parser.add_argument(
        "--gain",
        type=float,
        help="cursor speed: shrinks the box around its centre, e.g. 1.5 = 1.5x faster "
        "(default 1, or 2 with --right/--left)",
    )
    hand = parser.add_mutually_exclusive_group()
    hand.add_argument(
        "--right",
        action="store_true",
        help="preset for a right hand resting low: --map-x 0.5,0.85 --map-y 0.5,0.85 --gain 2 "
        "(not with --map-x/--map-y; --gain still applies)",
    )
    hand.add_argument(
        "--left",
        action="store_true",
        help="the --right preset mirrored for a left hand: --map-x 0.15,0.5 (untested)",
    )
    args = parser.parse_args(argv)
    preset = RIGHT_PRESET if args.right else LEFT_PRESET if args.left else None
    if preset:
        if args.map_x or args.map_y:
            parser.error("--right/--left set the box itself; drop --map-x/--map-y or the preset")
        args.map_x, args.map_y = preset["map_x"], preset["map_y"]
    args.map_x = args.map_x or defaults.map_x
    args.map_y = args.map_y or defaults.map_y
    if args.gain is None:
        args.gain = preset["gain"] if preset else 1.0
    try:
        args.map_x, args.map_y = scale_box(args.map_x, args.gain), scale_box(args.map_y, args.gain)
    except ValueError as e:
        parser.error(str(e))
    if args.live and not args.check:
        try:
            mouse.parse_hotkey(args.hotkey)  # fail fast on a typo, before the camera opens
        except ValueError as e:
            parser.error(str(e))
    return args


def main() -> int:
    args = parse_args()
    if args.check:
        return self_check()
    params = Params(map_x=args.map_x, map_y=args.map_y)
    return run(
        args.camera, args.width, args.height, args.min_detection, args.live, args.hotkey, params
    )


if __name__ == "__main__":
    sys.exit(main())
