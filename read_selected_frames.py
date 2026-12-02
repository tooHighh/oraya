"""Evaluate existing OCR on only the images listed in a selection manifest."""

import argparse
import csv
import json
import math
from datetime import datetime
from pathlib import Path
from time import perf_counter
from uuid import uuid4

# save_frame's main guard keeps its database workflow inactive on import.
from save_frame import extract_text, load_image

PROJECT_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = PROJECT_DIR / "data" / "video_ocr"
REQUIRED_COLUMNS = {"image_filename", "video_relative_time_seconds", "sharpness"}


def process_entry(row, manifest_folder):
    result = {
        "filename": row.get("image_filename"),
        "video_relative_time_seconds": row.get("video_relative_time_seconds"),
        "sharpness": row.get("sharpness"),
        "ocr_method": None,
        "text": "",
        "ocr_processing_seconds": None,
        "error": None,
    }
    try:
        for key in ("video_relative_time_seconds", "sharpness"):
            value = float(result[key])
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"Invalid {key}: {result[key]!r}")
            result[key] = value

        filename = result["filename"]
        if not filename or not filename.strip():
            raise ValueError("Missing image filename")
        relative_path = Path(filename)
        if relative_path.is_absolute() or relative_path.drive or relative_path.root:
            raise ValueError("Image filename must be relative to the manifest folder")
        image_path = (manifest_folder / relative_path).resolve()
        if not image_path.is_relative_to(manifest_folder):
            raise ValueError("Image path escapes the manifest folder")
        if not image_path.is_file():
            raise FileNotFoundError(f"Manifest image not found: {image_path}")

        with load_image(image_path) as image:
            start = perf_counter()
            try:
                result["text"], result["ocr_method"] = extract_text(image)
            finally:
                result["ocr_processing_seconds"] = perf_counter() - start
    except Exception as error:
        # One bad entry or OCR failure must not stop the other manifest images.
        result["error"] = f"{type(error).__name__}: {error}"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path,
                        help="Path to selected_frames.csv (relative paths use the current directory)")
    args = parser.parse_args()
    try:
        manifest = args.manifest.resolve()
        with manifest.open("r", newline="", encoding="utf-8-sig") as source:
            reader = csv.DictReader(source)
            missing = REQUIRED_COLUMNS - set(reader.fieldnames or [])
            if missing:
                raise ValueError(f"Manifest is missing columns: {', '.join(sorted(missing))}")
            entries = list(reader)
        if not entries:
            raise ValueError("Manifest contains no image entries")

        run_name = datetime.now().strftime("%Y%m%d_%H%M%S_%f") + "_" + uuid4().hex[:8]
        run_dir = OUTPUT_DIR / run_name
        run_dir.mkdir(parents=True, exist_ok=False)
        print(f"Manifest: {manifest}", flush=True)
        print("Timestamps are video-relative seconds, not wall-clock capture dates.", flush=True)
        results = []
        for row in entries:
            result = process_entry(row, manifest.parent)
            results.append(result)
            print(f"\n{result['filename']} | video-relative {result['video_relative_time_seconds']}s"
                  f" | sharpness {result['sharpness']}", flush=True)
            elapsed = result["ocr_processing_seconds"]
            print(f"Method: {result['ocr_method'] or '[unavailable]'} | "
                  f"OCR time: {f'{elapsed:.3f}s' if elapsed is not None else '[not started]'}",
                  flush=True)
            if result["error"]:
                print(f"Error: {result['error']}", flush=True)
            else:
                print(result["text"] if result["text"] else "[Empty OCR result]", flush=True)

        output_path = run_dir / "ocr_results.json"
        payload = {
            "manifest": str(manifest),
            "timestamp_convention": "Approximate video-relative seconds; not wall-clock capture dates",
            "timing_convention": "extract_text() duration only; excludes image loading",
            "results": results,
        }
        with output_path.open("w", encoding="utf-8") as output:
            json.dump(payload, output, ensure_ascii=False, indent=2, allow_nan=False)
            output.write("\n")
        failures = sum(result["error"] is not None for result in results)
        empty = sum(result["error"] is None and result["text"] == "" for result in results)
        print(f"\nProcessed {len(results)} entries; failures: {failures}; empty OCR results: {empty}")
        print(f"UTF-8 JSON: {output_path}")
        return 1 if failures else 0
    except (OSError, ValueError, csv.Error) as error:
        print(f"Error: {type(error).__name__}: {error}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
