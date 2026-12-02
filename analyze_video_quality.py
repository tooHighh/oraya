"""Measure sampled video frames; scores are measurements, not blur labels."""

import csv
import math
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import cv2

PROJECT_DIR = Path(__file__).resolve().parent
VIDEO_PATH = PROJECT_DIR / "data" / "walkthrough.mp4"
OUTPUT_DIR = PROJECT_DIR / "data" / "video_quality"
SAMPLE_INTERVAL = 0.5
MEASUREMENT_WIDTH = 640


def main():
    if not VIDEO_PATH.is_file():
        print(f"Error: video not found: {VIDEO_PATH}")
        return 1

    capture = cv2.VideoCapture(str(VIDEO_PATH))
    try:
        if not capture.isOpened():
            print(f"Error: OpenCV could not open: {VIDEO_PATH}")
            return 1

        fps = capture.get(cv2.CAP_PROP_FPS)
        valid_fps = math.isfinite(fps) and fps > 0
        reported_count = capture.get(cv2.CAP_PROP_FRAME_COUNT)
        print(f"Video: {VIDEO_PATH}")
        print(f"Reported FPS: {fps if valid_fps else 'unavailable or invalid'}")
        print("Frame indices are zero-based; video times are approximate.")

        run_name = datetime.now().strftime("%Y%m%d_%H%M%S_%f") + "_" + uuid4().hex[:8]
        run_dir = OUTPUT_DIR / run_name
        run_dir.mkdir(parents=True, exist_ok=False)
        csv_path = run_dir / "measurements.csv"
        print(f"Output folder: {run_dir}")

        highest = []
        lowest = []
        previous_timestamp = None
        use_fps = False
        next_sample_time = 0.0
        last_sample_index = None
        decoded_count = 0
        sample_count = 0

        with csv_path.open("w", newline="", encoding="utf-8") as output:
            writer = csv.writer(output)
            writer.writerow([
                "frame_index", "approximate_video_time_seconds",
                "sharpness_laplacian_variance", "mean_grayscale_brightness",
            ])
            while True:
                success, frame = capture.read()
                if not success:
                    break
                if frame is None or frame.size == 0:
                    print(f"Error: empty decoded frame at index {decoded_count}.")
                    return 1

                frame_index = decoded_count
                decoded_count += 1
                if not use_fps:
                    timestamp = capture.get(cv2.CAP_PROP_POS_MSEC) / 1000
                    if (
                        not math.isfinite(timestamp)
                        or timestamp < 0
                        or (previous_timestamp is not None and timestamp <= previous_timestamp)
                    ):
                        if not valid_fps:
                            print("Error: unavailable/non-increasing timestamps and no valid FPS for fallback.")
                            return 1
                        use_fps = True
                        print(
                            f"Timestamp fallback at frame {frame_index}: unavailable/non-increasing "
                            "video timestamp; using frame_index / FPS for the rest of this run."
                        )
                        # Continue sampling at roughly 0.5-second intervals in the new clock.
                        next_sample_time = (
                            last_sample_index / fps + SAMPLE_INTERVAL
                            if last_sample_index is not None else 0.0
                        )
                    else:
                        previous_timestamp = timestamp

                if use_fps:
                    timestamp = frame_index / fps
                if timestamp + 1e-9 < next_sample_time:
                    continue

                height, width = frame.shape[:2]
                measurement_height = max(1, round(height * MEASUREMENT_WIDTH / width))
                measurement = cv2.resize(
                    frame, (MEASUREMENT_WIDTH, measurement_height),
                    interpolation=cv2.INTER_AREA if width >= MEASUREMENT_WIDTH else cv2.INTER_LINEAR,
                )
                grayscale = cv2.cvtColor(measurement, cv2.COLOR_BGR2GRAY)
                sharpness = float(cv2.Laplacian(grayscale, cv2.CV_64F).var())
                brightness = float(grayscale.mean())
                writer.writerow([frame_index, f"{timestamp:.6f}", f"{sharpness:.6f}", f"{brightness:.6f}"])
                sample_count += 1
                last_sample_index = frame_index

                # Keep only the three extremes at each end, at decoded resolution.
                record = (sharpness, frame_index, timestamp, frame)
                highest.append(record)
                highest.sort(key=lambda item: (-item[0], item[1]))
                del highest[3:]
                lowest.append(record)
                lowest.sort(key=lambda item: (item[0], item[1]))
                del lowest[3:]
                # Skip any missed slots instead of sampling a burst after a timestamp jump.
                slots = math.floor((timestamp - next_sample_time) / SAMPLE_INTERVAL) + 1
                next_sample_time += max(1, slots) * SAMPLE_INTERVAL

        if decoded_count == 0:
            print("Error: no frames could be decoded.")
            return 1
        if math.isfinite(reported_count) and reported_count > decoded_count + 1:
            print(
                f"Warning: decoding stopped after {decoded_count} frames, but metadata reports "
                f"{reported_count:g}; possible early decode failure or inaccurate metadata."
            )

        print(f"Decoded frames: {decoded_count}; sampled frames: {sample_count}")
        print(f"Sharpness range: {lowest[0][0]:.6f} to {highest[0][0]:.6f}")
        print(f"Timestamp source: {'frame_index / FPS fallback (see above)' if use_fps else 'video timestamps; no fallback needed'}")
        print(f"CSV: {csv_path}")
        failures = 0
        for label, records in (("highest", highest), ("lowest", lowest)):
            for rank, (score, frame_index, timestamp, frame) in enumerate(records, start=1):
                path = run_dir / f"{label}_{rank}_frame_{frame_index:06d}_score_{score:.3f}.png"
                if not cv2.imwrite(str(path), frame):
                    print(f"Error: image write failed: {path}")
                    failures += 1
                else:
                    print(f"Saved: {path} (approx. {timestamp:.3f}s; {frame.shape[1]} x {frame.shape[0]})")
        if sample_count < 3:
            print("Warning: fewer than three samples available at each end.")
        print("Scores are measurements, not proven sharp/blurry labels; no rejection threshold applied.")
        return 1 if failures else 0
    except (cv2.error, OSError) as error:
        print(f"Error: {type(error).__name__}: {error}")
        return 1
    finally:
        capture.release()


if __name__ == "__main__":
    raise SystemExit(main())
