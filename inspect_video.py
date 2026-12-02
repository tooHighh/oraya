"""Inspect a phone video and save three approximate preview frames."""

import math
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import cv2

PROJECT_DIR = Path(__file__).resolve().parent
VIDEO_PATH = PROJECT_DIR / "data" / "walkthrough.mp4"
PREVIEW_DIR = PROJECT_DIR / "data" / "video_preview"


def positive_metadata(capture, property_id):
    value = capture.get(property_id)
    return value if math.isfinite(value) and value > 0 else None


def main():
    if not VIDEO_PATH.is_file():
        print(f"Error: video not found: {VIDEO_PATH}")
        return 1

    capture = cv2.VideoCapture(str(VIDEO_PATH))
    try:
        if not capture.isOpened():
            print(f"Error: OpenCV could not open: {VIDEO_PATH}")
            return 1

        width = positive_metadata(capture, cv2.CAP_PROP_FRAME_WIDTH)
        height = positive_metadata(capture, cv2.CAP_PROP_FRAME_HEIGHT)
        fps = positive_metadata(capture, cv2.CAP_PROP_FPS)
        count = positive_metadata(capture, cv2.CAP_PROP_FRAME_COUNT)

        print(f"Video: {VIDEO_PATH}")
        for label, value in (
            ("Reported width (pixels)", width),
            ("Reported height (pixels)", height),
            ("Reported FPS", fps),
            ("Reported frame count", count),
        ):
            print(f"{label}: {value if value is not None else 'unavailable or invalid'}")

        duration = count / fps if count is not None and fps is not None else None
        if duration is None or not math.isfinite(duration) or duration <= 0:
            print("Estimated duration: unavailable; valid FPS and frame count required.")
            print("Error: cannot calculate 10%, 50%, and 90% preview timestamps.")
            return 1

        print(f"Estimated duration: {duration:.3f} seconds (frame count / FPS)")
        run_name = datetime.now().strftime("%Y%m%d_%H%M%S_%f") + "_" + uuid4().hex[:8]
        run_dir = PREVIEW_DIR / run_name
        run_dir.mkdir(parents=True, exist_ok=False)
        print(f"Preview folder: {run_dir}")

        failures = 0
        for percent in (10, 50, 90):
            requested_seconds = duration * percent / 100
            print(f"\n{percent}%: requested/approximate timestamp {requested_seconds:.3f} seconds")
            if not capture.set(cv2.CAP_PROP_POS_MSEC, requested_seconds * 1000):
                print("Error: video backend rejected timestamp seeking.")
                failures += 1
                continue

            success, frame = capture.read()
            if not success or frame is None or frame.size == 0:
                print("Error: could not decode a frame at this approximate timestamp.")
                failures += 1
                continue

            output_path = run_dir / f"preview_{percent:02d}pct_requested_{requested_seconds:.3f}s.jpg"
            if not cv2.imwrite(str(output_path), frame):
                print(f"Error: image write failed: {output_path}")
                failures += 1
                continue

            print(f"Saved: {output_path}")
            print(f"Decoded preview size: {frame.shape[1]} x {frame.shape[0]} pixels")

        print(f"\nSaved {3 - failures}/3 previews. Seeking timestamps are approximate.")
        return 1 if failures else 0
    except (cv2.error, OSError) as error:
        print(f"Error: {type(error).__name__}: {error}")
        return 1
    finally:
        capture.release()


if __name__ == "__main__":
    raise SystemExit(main())
