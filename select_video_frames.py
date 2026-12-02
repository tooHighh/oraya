"""Select the sharpest sampled frame in each video-relative interval."""

import argparse
import csv
import math
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import cv2
import numpy as np

from analyze_video_change import difference_hash
from analyze_video_quality import MEASUREMENT_WIDTH, SAMPLE_INTERVAL

PROJECT_DIR = Path(__file__).resolve().parent
VIDEO_PATH = PROJECT_DIR / "data" / "walkthrough.mp4"
OUTPUT_DIR = PROJECT_DIR / "data" / "selected_frames"


def measure_quality(frame):
    height, width = frame.shape[:2]
    measurement = cv2.resize(
        frame, (MEASUREMENT_WIDTH, max(1, round(height * MEASUREMENT_WIDTH / width))),
        interpolation=cv2.INTER_AREA if width >= MEASUREMENT_WIDTH else cv2.INTER_LINEAR,
    )
    grayscale = cv2.cvtColor(measurement, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(grayscale, cv2.CV_64F).var()), float(grayscale.mean())


def write_image(path, image):
    if not cv2.imwrite(str(path), image):
        raise OSError(f"Image write failed: {path}")


def save_contact_sheet(run_dir, selected):
    columns = min(3, len(selected))
    rows = (len(selected) + columns - 1) // columns
    panel_width, image_height, header_height = 320, 426, 65
    panel_height = image_height + header_height
    sheet = np.zeros((rows * panel_height, columns * panel_width, 3), dtype=np.uint8)
    for position, record in enumerate(selected):
        frame = cv2.imread(str(run_dir / record["image_filename"]))
        if frame is None:
            raise OSError(f"Cannot read saved image: {record['image_filename']}")
        height, width = frame.shape[:2]
        scale = min(panel_width / width, image_height / height)
        thumbnail = cv2.resize(
            frame, (max(1, round(width * scale)), max(1, round(height * scale))),
            interpolation=cv2.INTER_AREA if scale <= 1 else cv2.INTER_LINEAR,
        )
        x = (position % columns) * panel_width
        y = (position // columns) * panel_height
        left = x + (panel_width - thumbnail.shape[1]) // 2
        top = y + header_height + (image_height - thumbnail.shape[0]) // 2
        sheet[top:top + thumbnail.shape[0], left:left + thumbnail.shape[1]] = thumbnail
        for offset, text in (
            (23, f"Video-relative: ~{record['video_relative_time_seconds']:.3f}s"),
            (49, f"Sharpness: {record['sharpness']:.3f}"),
        ):
            cv2.putText(sheet, text, (x + 9, y + offset), cv2.FONT_HERSHEY_SIMPLEX,
                        0.52, (255, 255, 255), 1, cv2.LINE_AA)
    path = run_dir / "contact_sheet.png"
    write_image(path, sheet)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interval-seconds", type=float, default=2.0,
                        help="Selection interval in video seconds (default: 2)")
    args = parser.parse_args()
    interval_seconds = args.interval_seconds
    if not math.isfinite(interval_seconds) or interval_seconds <= 0:
        parser.error("--interval-seconds must be finite and greater than zero")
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
        print(f"Selection interval: {interval_seconds:g} seconds; sampling interval: {SAMPLE_INTERVAL:g} seconds")
        print("All timestamps/intervals are approximate VIDEO-RELATIVE seconds, not capture dates.")
        # This name identifies the processing run only, not when the video was captured.
        run_name = datetime.now().strftime("%Y%m%d_%H%M%S_%f") + "_" + uuid4().hex[:8]
        run_dir = OUTPUT_DIR / run_name
        run_dir.mkdir(parents=True, exist_ok=False)
        print(f"Output folder: {run_dir}")

        winners = {}  # Metadata only: winning images are written directly to disk.
        previous_timestamp = None
        last_sample_index = None
        use_fps = False
        next_sample_time = 0.0
        decoded_count = sample_count = 0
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

            sharpness, brightness = measure_quality(frame)
            sample_count += 1
            interval = math.floor(timestamp / interval_seconds)
            existing = winners.get(interval)
            # Strictly higher scores win; ties retain the earlier sampled frame.
            if existing is None or sharpness > existing["sharpness"]:
                filename = f"interval_{interval:06d}.png"
                write_image(run_dir / filename, frame)
                winners[interval] = {
                    "interval_start_video_seconds": interval * interval_seconds,
                    "interval_end_video_seconds": (interval + 1) * interval_seconds,
                    "frame_index": frame_index,
                    "video_relative_time_seconds": timestamp,
                    "sharpness": sharpness,
                    "brightness": brightness,
                    "image_filename": filename,
                    "dhash": difference_hash(frame),
                }
            last_sample_index = frame_index
            slots = math.floor((timestamp - next_sample_time) / SAMPLE_INTERVAL) + 1
            next_sample_time += max(1, slots) * SAMPLE_INTERVAL

        if not winners:
            print("Error: no sampled frames could be decoded.")
            return 1
        if math.isfinite(reported_count) and reported_count > decoded_count + 1:
            print(f"Warning: decoding stopped after {decoded_count} frames, but metadata reports "
                  f"{reported_count:g}; possible early decode failure or inaccurate metadata.")
        selected = [winners[key] for key in sorted(winners)]
        csv_path = run_dir / "selected_frames.csv"
        fields = ["interval_start_video_seconds", "interval_end_video_seconds", "frame_index",
                  "video_relative_time_seconds", "sharpness", "brightness", "image_filename",
                  "dhash_distance_from_previous_selected"]
        with csv_path.open("w", newline="", encoding="utf-8") as output:
            writer = csv.DictWriter(output, fieldnames=fields)
            writer.writeheader()
            previous_hash = None
            for record in selected:
                row = {key: record[key] for key in fields[:-1]}
                row[fields[-1]] = ((record["dhash"] ^ previous_hash).bit_count()
                                   if previous_hash is not None else "")
                writer.writerow(row)
                previous_hash = record["dhash"]
                print(f"Selected video-relative ~{record['video_relative_time_seconds']:.3f}s: "
                      f"frame {record['frame_index']}, sharpness {record['sharpness']:.6f}; "
                      f"{run_dir / record['image_filename']}")
        sheet_path = save_contact_sheet(run_dir, selected)
        print(f"Decoded: {decoded_count}; sampled: {sample_count}; selected: {len(selected)}")
        print(f"Timestamp source: {'frame_index / FPS fallback (see above)' if use_fps else 'video timestamps; no fallback needed'}")
        print(f"CSV: {csv_path}")
        print(f"Contact sheet: {sheet_path}")
        print("No blur cutoff or dHash rejection applied. Final occupied interval included.")
        return 0
    except (cv2.error, OSError) as error:
        print(f"Error: {type(error).__name__}: {error}")
        return 1
    finally:
        capture.release()


if __name__ == "__main__":
    raise SystemExit(main())
