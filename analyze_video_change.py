"""Measure approximate visual change between consecutive sampled frames."""

import csv
import math
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import cv2
import numpy as np

PROJECT_DIR = Path(__file__).resolve().parent
VIDEO_PATH = PROJECT_DIR / "data" / "walkthrough.mp4"
OUTPUT_DIR = PROJECT_DIR / "data" / "video_change"
SAMPLE_INTERVAL = 0.5
MEASUREMENT_WIDTH = 640


def difference_hash(frame):
    grayscale = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    small = cv2.resize(grayscale, (9, 8), interpolation=cv2.INTER_AREA)
    value = 0
    for bit in (small[:, :-1] > small[:, 1:]).flat:
        value = (value << 1) | int(bit)
    return value


def measure_sharpness(frame):
    height, width = frame.shape[:2]
    measurement = cv2.resize(
        frame, (MEASUREMENT_WIDTH, max(1, round(height * MEASUREMENT_WIDTH / width))),
        interpolation=cv2.INTER_AREA if width >= MEASUREMENT_WIDTH else cv2.INTER_LINEAR,
    )
    grayscale = cv2.cvtColor(measurement, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(grayscale, cv2.CV_64F).var())


def comparison_image(previous, current, distance):
    # Fit each image within its own panel without stretching its aspect ratio.
    panel_width, panel_height, header_height = 480, 640, 80
    canvas = np.zeros((panel_height + header_height, panel_width * 2, 3), dtype=np.uint8)
    for panel, (index, timestamp, frame) in enumerate((previous, current)):
        height, width = frame.shape[:2]
        scale = min(panel_width / width, panel_height / height)
        resized = cv2.resize(
            frame, (max(1, round(width * scale)), max(1, round(height * scale))),
            interpolation=cv2.INTER_AREA if scale <= 1 else cv2.INTER_LINEAR,
        )
        left = panel * panel_width + (panel_width - resized.shape[1]) // 2
        top = header_height + (panel_height - resized.shape[0]) // 2
        canvas[top:top + resized.shape[0], left:left + resized.shape[1]] = resized
        cv2.putText(canvas, f"Frame {index} | approx. {timestamp:.3f}s",
                    (panel * panel_width + 12, 27), cv2.FONT_HERSHEY_SIMPLEX,
                    0.57, (255, 255, 255), 1, cv2.LINE_AA)
    cv2.putText(canvas, f"dHash Hamming distance: {distance}/64",
                (12, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 1, cv2.LINE_AA)
    return canvas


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

        largest, smallest = [], []
        previous_timestamp = None
        previous_sample = None
        previous_hash = None
        last_sample_index = None
        use_fps = False
        next_sample_time = 0.0
        decoded_count = sample_count = 0

        with csv_path.open("w", newline="", encoding="utf-8") as output:
            writer = csv.writer(output)
            writer.writerow(["frame_index", "approximate_video_time_seconds",
                             "dhash_distance_from_previous_sample", "sharpness_laplacian_variance"])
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
                    if (not math.isfinite(timestamp) or timestamp < 0
                            or (previous_timestamp is not None and timestamp <= previous_timestamp)):
                        if not valid_fps:
                            print("Error: unavailable/non-increasing timestamps and no valid FPS for fallback.")
                            return 1
                        use_fps = True
                        print(f"Timestamp fallback at frame {frame_index}: unavailable/non-increasing "
                              "video timestamp; using frame_index / FPS for the rest of this run.")
                        next_sample_time = (last_sample_index / fps + SAMPLE_INTERVAL
                                            if last_sample_index is not None else 0.0)
                    else:
                        previous_timestamp = timestamp
                if use_fps:
                    timestamp = frame_index / fps
                if timestamp + 1e-9 < next_sample_time:
                    continue

                current_hash = difference_hash(frame)
                distance = ((current_hash ^ previous_hash).bit_count()
                            if previous_hash is not None else "")
                sharpness = measure_sharpness(frame)
                writer.writerow([frame_index, f"{timestamp:.6f}", distance, f"{sharpness:.6f}"])
                sample_count += 1
                current_sample = (frame_index, timestamp, frame)
                if previous_sample is not None:
                    record = (distance, previous_sample, current_sample)
                    largest.append(record)
                    largest.sort(key=lambda item: (-item[0], item[2][0]))
                    del largest[3:]
                    smallest.append(record)
                    smallest.sort(key=lambda item: (item[0], item[2][0]))
                    del smallest[3:]
                previous_sample = current_sample
                previous_hash = current_hash
                last_sample_index = frame_index
                slots = math.floor((timestamp - next_sample_time) / SAMPLE_INTERVAL) + 1
                next_sample_time += max(1, slots) * SAMPLE_INTERVAL

        if decoded_count == 0:
            print("Error: no frames could be decoded.")
            return 1
        if math.isfinite(reported_count) and reported_count > decoded_count + 1:
            print(f"Warning: decoding stopped after {decoded_count} frames, but metadata reports "
                  f"{reported_count:g}; possible early decode failure or inaccurate metadata.")
        print(f"Decoded frames: {decoded_count}; sampled frames: {sample_count}; pairs: {max(0, sample_count - 1)}")
        print(f"Timestamp source: {'frame_index / FPS fallback (see above)' if use_fps else 'video timestamps; no fallback needed'}")
        print(f"CSV: {csv_path}")
        if not largest:
            print("Error: fewer than two sampled frames; no comparisons available.")
            return 1
        print(f"Distance range: {smallest[0][0]} to {largest[0][0]} (out of 64)")
        failures = 0
        for label, records in (("largest", largest), ("smallest", smallest)):
            for rank, (distance, previous, current) in enumerate(records, start=1):
                path = run_dir / f"{label}_{rank}_frames_{previous[0]:06d}_{current[0]:06d}_distance_{distance:02d}.png"
                if not cv2.imwrite(str(path), comparison_image(previous, current, distance)):
                    print(f"Error: image write failed: {path}")
                    failures += 1
                else:
                    print(f"Saved: {path} (approx. {previous[1]:.3f}s -> {current[1]:.3f}s)")
        if len(largest) < 3:
            print("Warning: fewer than three comparison pairs available at each end.")
        print("dHash measures approximate visual change. A low distance does not guarantee identical content or text.")
        print("No thresholds applied or frames discarded.")
        return 1 if failures else 0
    except (cv2.error, OSError) as error:
        print(f"Error: {type(error).__name__}: {error}")
        return 1
    finally:
        capture.release()


if __name__ == "__main__":
    raise SystemExit(main())
