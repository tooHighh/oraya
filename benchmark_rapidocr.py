"""Compare two CPU RapidOCR passes with saved Tesseract results."""

import argparse
import csv
import hashlib
import json
import math
import sys
import textwrap
from datetime import datetime
from enum import Enum
from importlib.metadata import version
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import cv2
import numpy as np
import onnxruntime as ort
from omegaconf import OmegaConf
from PIL import Image, ImageDraw, ImageFont
from rapidocr import RapidOCR
from rapidocr.inference_engine.base import FileInfo, InferSession
from rapidocr.utils.typings import EngineType

PROJECT_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = PROJECT_DIR / "data" / "rapidocr_benchmark"


def json_value(value):
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(key): json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_value(item) for item in value]
    return value


def describe_error(error):
    parts = []
    while error is not None:
        parts.append(f"{type(error).__name__}: {error}")
        error = error.__cause__
    return " <- ".join(parts)


def read_inputs(manifest, baseline_path):
    with manifest.open(newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        required = {"image_filename", "video_relative_time_seconds", "sharpness"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError("Manifest lacks image_filename, video_relative_time_seconds, or sharpness")
        entries = list(reader)
    if not entries:
        raise ValueError("Manifest has no image entries")
    with baseline_path.open(encoding="utf-8") as source:
        baseline = json.load(source)["results"]
    names = [item["filename"] for item in baseline]
    if len(names) != len(set(names)):
        raise ValueError("Baseline has duplicate filenames; matching would be ambiguous")
    manifest_names = [item["image_filename"] for item in entries]
    if len(manifest_names) != len(set(manifest_names)):
        raise ValueError("Manifest has duplicate filenames")
    return entries, {item["filename"]: item for item in baseline}


def validated_image(entry, folder):
    relative = Path(entry["image_filename"])
    if not entry["image_filename"] or relative.is_absolute() or relative.drive or relative.root:
        raise ValueError("Image filename must be relative to the manifest folder")
    path = (folder / relative).resolve()
    if not path.is_relative_to(folder):
        raise ValueError("Image path escapes the manifest folder")
    if not path.is_file():
        raise FileNotFoundError(f"Image not found: {path}")
    timestamp = float(entry["video_relative_time_seconds"])
    if not math.isfinite(timestamp) or timestamp < 0:
        raise ValueError("Invalid video-relative timestamp")
    # Original full-resolution color image, without measurement resizing or grayscale.
    frame = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if frame is None:
        raise OSError(f"Cannot decode image: {path}")
    return frame


def annotate(frame, detections, output_path, timestamp):
    font_path = Path("C:/Windows/Fonts/arial.ttf")
    font = ImageFont.truetype(str(font_path), 23) if font_path.is_file() else ImageFont.load_default()
    image = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    lines = [f"Video-relative ~{timestamp:.3f}s", "Recognition model scores (not correctness probabilities)"]
    draw = ImageDraw.Draw(image)
    for index, detection in enumerate(detections, start=1):
        points = [tuple(point) for point in detection["box"]]
        draw.line(points + points[:1], fill="lime", width=4)
        draw.text(points[0], str(index), font=font, fill="red", stroke_width=1)
        lines.extend(textwrap.wrap(f"{index}. {detection['text']} | score {detection['model_score']:.3f}", width=45))
    if not detections:
        lines.append("[No detections]")
    canvas = Image.new("RGB", (image.width + 660, max(image.height, 25 + 34 * len(lines))), "white")
    canvas.paste(image, (0, 0))
    draw = ImageDraw.Draw(canvas)
    for index, line in enumerate(lines):
        draw.text((image.width + 15, 15 + index * 34), line, font=font, fill="black")
    canvas.save(output_path, quality=90)


def infer_one(engine, entry, folder):
    result = {"detections": [], "text": "", "processing_seconds": None,
              "error": None, "preview": None, "preview_error": None}
    frame = None
    try:
        frame = validated_image(entry, folder)
        start = perf_counter()
        try:
            output = engine(frame)
        finally:
            result["processing_seconds"] = perf_counter() - start
        if output.txts is not None:
            if output.boxes is None or output.scores is None:
                raise ValueError("OCR returned text without boxes or scores")
            if not (len(output.txts) == len(output.boxes) == len(output.scores)):
                raise ValueError("OCR returned inconsistent detection lengths")
            result["detections"] = [
                {"text": text, "box": np.asarray(box).tolist(), "model_score": float(score)}
                for text, box, score in zip(output.txts, output.boxes, output.scores)
            ]
            result["text"] = "\n".join(output.txts)
    except Exception as error:
        result["error"] = describe_error(error)
    return result, frame


def main():
    # Windows redirected consoles may otherwise reject multilingual OCR text.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--baseline-json", required=True, type=Path)
    args = parser.parse_args()
    payload = None
    output_path = None

    def save_results():
        with output_path.open("w", encoding="utf-8") as output:
            json.dump(json_value(payload), output, ensure_ascii=False, indent=2, allow_nan=False)
            output.write("\n")

    try:
        manifest, baseline_path = args.manifest.resolve(), args.baseline_json.resolve()
        entries, baseline = read_inputs(manifest, baseline_path)
        run_dir = OUTPUT_DIR / (datetime.now().strftime("%Y%m%d_%H%M%S_%f") + "_" + uuid4().hex[:8])
        run_dir.mkdir(parents=True, exist_ok=False)
        output_path = run_dir / "benchmark_results.json"
        names = {entry["image_filename"] for entry in entries}
        payload = {
            "manifest": str(manifest), "baseline_json": str(baseline_path),
            "python": sys.version, "interpreter": sys.executable,
            "packages": {name: version(name) for name in ("rapidocr", "onnxruntime", "numpy", "Pillow")},
            "cv2_version": cv2.__version__, "available_providers": ort.get_available_providers(),
            "unmatched_manifest_filenames": sorted(names - baseline.keys()),
            "unmatched_baseline_filenames": sorted(baseline.keys() - names),
            "timing_convention": "perf_counter wall-clock seconds; engine(frame) only, excluding image loading and previews; baseline timings loaded unchanged",
            "score_convention": "Recognition model scores, not probabilities of correctness; default text-score filtering retained",
            "timestamp_convention": "Approximate video-relative seconds, not wall-clock capture dates",
            "models": [], "initialization": {}, "results": [], "error": None,
        }
        print(f"Output folder: {run_dir}", flush=True)
        print(f"Unmatched manifest entries: {payload['unmatched_manifest_filenames']}", flush=True)
        print(f"Unmatched baseline entries: {payload['unmatched_baseline_filenames']}", flush=True)
        if "CPUExecutionProvider" not in ort.get_available_providers():
            raise RuntimeError("CPUExecutionProvider is unavailable")

        params = {f"{section}.engine_type": EngineType.ONNXRUNTIME for section in ("Det", "Cls", "Rec")}
        params.update({f"EngineConfig.onnxruntime.use_{name}": False for name in ("cuda", "dml", "cann", "coreml")})
        initialization_start = perf_counter()
        try:
            engine = RapidOCR(params=params)
            payload["configuration"] = OmegaConf.to_container(engine.cfg, resolve=True)
            for section in ("Det", "Cls", "Rec"):
                cfg = engine.cfg[section]
                info = InferSession.get_model_url(FileInfo(cfg.engine_type, cfg.ocr_version, cfg.task_type, cfg.lang_type, cfg.model_type))
                path = Path(engine.cfg.Global.model_root_dir) / Path(info["model_dir"]).name
                cached_valid = False
                if path.is_file():
                    with path.open("rb") as model_file:
                        cached_valid = hashlib.file_digest(model_file, "sha256").hexdigest() == info["SHA256"]
                payload["models"].append({
                    "stage": section, "name": path.name, "path": str(path),
                    "url": info["model_dir"], "expected_sha256": info["SHA256"],
                    "configured_language": cfg.lang_type,
                    "supported_language_codes": RapidOCR.list_supported_langs(cfg.task_type, cfg.ocr_version, cfg.model_type),
                    "cached_checksum_valid_before_initialization": cached_valid,
                    "download_needed": not cached_valid,
                })
            # RapidOCR 3.10.0 initializes lazily. These inspected loader hooks ensure
            # session/model loading is measured separately, without a hidden warm-up inference.
            for model, loader in zip(payload["models"], (engine._load_det_model, engine._load_cls_model, engine._load_rec_model)):
                component = loader()
                providers = component.session.session.get_providers()
                model["session_providers"] = providers
                model["downloaded_during_initialization"] = model["download_needed"]
                if providers != ["CPUExecutionProvider"]:
                    raise RuntimeError(f"Unexpected providers for {model['stage']}: {providers}")
                print(f"Model: {model['name']} | language {json_value(model['configured_language'])} | {providers} | downloaded: {model['download_needed']}", flush=True)
        finally:
            payload["initialization"] = {
                "seconds": perf_counter() - initialization_start,
                "includes_model_download_time": any(model["download_needed"] for model in payload["models"]),
                "scope": "Engine construction, checksum/model discovery, and explicit lazy-model/session loading; no inference",
            }
        print(f"Initialization: {payload['initialization']['seconds']:.3f}s; includes download time: {payload['initialization']['includes_model_download_time']}", flush=True)
        for entry in entries:
            payload["results"].append({
                "filename": entry["image_filename"],
                "video_relative_time_seconds": entry["video_relative_time_seconds"],
                "sharpness": entry["sharpness"],
                "tesseract_baseline": baseline.get(entry["image_filename"]), "passes": [],
            })
        for pass_number in (1, 2):
            print(f"\nPass {pass_number}", flush=True)
            for index, (entry, record) in enumerate(zip(entries, payload["results"])):
                result, frame = infer_one(engine, entry, manifest.parent)
                result["pass_number"] = pass_number
                if pass_number == 1 and frame is not None and result["error"] is None:
                    preview_path = run_dir / f"preview_{index:02d}_{Path(entry['image_filename']).stem}.jpg"
                    try:
                        annotate(frame, result["detections"], preview_path, float(entry["video_relative_time_seconds"]))
                        result["preview"] = preview_path.name
                    except Exception as error:
                        result["preview_error"] = describe_error(error)
                record["passes"].append(result)
                elapsed = result["processing_seconds"]
                print(f"{record['filename']} | video-relative {record['video_relative_time_seconds']}s | "
                      f"{f'{elapsed:.3f}s' if elapsed is not None else 'not timed'} | "
                      f"{result['error'] or repr(result['text'])}", flush=True)
                save_results()
        print("\nSaved Tesseract baseline (not rerun):", flush=True)
        for record in payload["results"]:
            item = record["tesseract_baseline"]
            print(f"{record['filename']}: {item['ocr_processing_seconds']}s | {item['text']!r}" if item else f"{record['filename']}: unmatched", flush=True)
        print(f"UTF-8 JSON: {output_path}", flush=True)
        return 1 if any(item["error"] or item["preview_error"] for record in payload["results"] for item in record["passes"]) else 0
    except Exception as error:
        message = describe_error(error)
        print(f"Error: {message}", flush=True)
        if payload is not None:
            payload["error"] = message
            try:
                save_results()
            except OSError as write_error:
                print(f"Could not save failure report: {write_error}", flush=True)
        print("Stopped without retrying. To run locally in PowerShell:", flush=True)
        print(f'& "{sys.executable}" -B "{Path(__file__).resolve()}" --manifest "{args.manifest.resolve()}" --baseline-json "{args.baseline_json.resolve()}"', flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
