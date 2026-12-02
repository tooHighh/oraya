"""Offline validation of schema-1 saved video runs. No OCR/database imports."""

import hashlib
import json
import math
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath

PROJECT_DIR = Path(__file__).resolve().parent
RUN_ID = re.compile(r"[0-9]{8}T[0-9]{6}_[0-9]{6}Z_[0-9a-f]{8}\Z")
FRAME_ID = re.compile(r"[A-Za-z0-9_-]{1,128}\Z")
HASH = re.compile(r"[0-9a-f]{64}\Z")
MAX_UINT = 2**64 - 1
# Explicit compatibility alias; never trust a root supplied by an input document.
LEGACY_PROJECT_ROOT = PureWindowsPath(r"C:\Users\LENOVO\Desktop\Oraya")


@dataclass(frozen=True)
class ValidatedRun:
    identity: str
    results_sha256: str
    results_project_path: str
    source_project_path: str
    started_utc: datetime
    finished_utc: datetime
    document: dict
    frames: list


def require(condition, message):
    if not condition:
        raise ValueError(message)


def object_fields(value, fields, label):
    require(isinstance(value, dict), f"{label} must be an object")
    missing = set(fields) - value.keys()
    require(not missing, f"{label} missing fields: {', '.join(sorted(missing))}")


def number(value, label, minimum=0, maximum=None, integer=False, nullable=False):
    if nullable and value is None:
        return
    types = (int,) if integer else (int, float)
    require(type(value) in types, f"{label} must be {'an integer' if integer else 'numeric'}")
    require(math.isfinite(value), f"{label} must be finite")
    require(value >= minimum and (maximum is None or value <= maximum), f"{label} is out of range")


def text(value, label, maximum=None, nonempty=False):
    require(isinstance(value, str), f"{label} must be text")
    require(not nonempty or bool(value), f"{label} cannot be empty")
    require(maximum is None or len(value) <= maximum, f"{label} is too long")


def finite_document(value, label="results"):
    """Also inspect nested model/config/provenance values and unknown fields."""
    if isinstance(value, dict):
        for key, item in value.items():
            finite_document(item, f"{label}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            finite_document(item, f"{label}[{index}]")
    elif type(value) is float:
        require(math.isfinite(value), f"{label} must be finite")
    elif type(value) is int:
        require(-(2**63) <= value <= MAX_UINT, f"{label} exceeds MySQL JSON integer range")
    elif isinstance(value, str):
        value.encode("utf-8")


def utc_datetime(value, label):
    text(value, label, nonempty=True)
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as error:
        raise ValueError(f"Invalid {label}") from error
    require(parsed.tzinfo is not None and parsed.utcoffset().total_seconds() == 0,
            f"{label} must have an explicit UTC offset")
    # MySQL DATETIME does not attach timezone information. Connection and data
    # are UTC; the complete original timestamp remains in provenance_json.
    require(parsed.year >= 1000, f"{label} is outside MySQL DATETIME range")
    return parsed.astimezone(timezone.utc).replace(tzinfo=None)


def project_file(value, project_root):
    path = Path(value)
    path = (path if path.is_absolute() else project_root / path).resolve()
    require(path.is_relative_to(project_root), "Results path escapes the project directory")
    require(path.is_file(), f"Results file not found: {path}")
    require(bool(RUN_ID.fullmatch(path.parent.name)), "Run folder must retain its generated processing-run identity")
    return path


def source_location(value, project_root, expected_hash):
    """Access alias only. Original document bytes/provenance remain unchanged."""
    raw = PureWindowsPath(value)
    require('..' not in raw.parts, "Source-video path contains traversal")
    path = Path(value)
    relocated = False
    if raw.is_absolute():
        try:
            suffix = raw.relative_to(LEGACY_PROJECT_ROOT)
        except ValueError:
            suffix = None
        if suffix is not None:
            path = project_root.joinpath(*suffix.parts)
            relocated = True
    path = (path if path.is_absolute() else project_root / path).resolve()
    require(path.is_relative_to(project_root), "Source-video path escapes the project directory")
    require(not relocated or path.is_file(), "Relocated source-video file is missing")
    if path.exists():
        require(path.is_file(), "Source-video path is not a file")
        with path.open('rb') as source:
            actual = hashlib.file_digest(source, 'sha256').hexdigest()
        require(actual == expected_hash, "Source-video SHA-256 mismatch at current location")
    return path


def no_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def validate_run(results_path, project_root=PROJECT_DIR):
    project_root = Path(project_root).resolve()
    path = project_file(results_path, project_root)
    raw = path.read_bytes()
    data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=no_duplicate_keys)
    object_fields(data, (
        "schema_version", "status", "phase", "run_started_at_utc", "run_finished_at_utc",
        "source_video", "video_metadata", "timestamps", "environment", "parameters", "counts",
        "durations_seconds", "ocr_engine_instances", "ocr_engine", "decode_incomplete",
        "warnings", "errors", "frames"), "results")
    finite_document(data)
    require(type(data["schema_version"]) is int and data["schema_version"] == 1, "Only schema_version 1 is supported")
    require(data["status"] == "complete" and data["phase"] == "finished", "Only completed, finished runs can be imported")
    require(data["decode_incomplete"] is False, "Run has incomplete video decoding")
    require(isinstance(data["warnings"], list) and all(isinstance(x, str) for x in data["warnings"]), "warnings must be a text array")
    require(data["errors"] == [], "Completed run cannot contain run errors")
    started = utc_datetime(data["run_started_at_utc"], "run_started_at_utc")
    finished = utc_datetime(data["run_finished_at_utc"], "run_finished_at_utc")
    require(finished >= started, "Processing finish precedes start")

    source = data["source_video"]
    object_fields(source, ("filename", "path", "sha256"), "source_video")
    text(source["filename"], "source filename", 255, True)
    require(bool(HASH.fullmatch(str(source["sha256"]))), "Invalid source-video SHA-256")
    text(source["path"], "source path", nonempty=True)
    source_path = source_location(source["path"], project_root, source["sha256"])
    require(source_path.name == source["filename"], "Source filename does not match source path")
    # Unmapped in-project sources may be archived; relocated aliases require a hash-verified file.
    source_relative = source_path.relative_to(project_root).as_posix()
    text(source_relative, "project-relative source path", 1024)

    metadata = data["video_metadata"]
    numeric_metadata = ("reported_width", "reported_height", "reported_fps", "reported_frame_count", "estimated_duration_seconds")
    object_fields(metadata, numeric_metadata + ("first_decoded_width", "first_decoded_height"), "video_metadata")
    for key in numeric_metadata:
        number(metadata[key], f"video_metadata.{key}", nullable=True)
        require(metadata[key] is None or metadata[key] > 0, f"{key} must be positive or null")
    for key in ("first_decoded_width", "first_decoded_height"):
        number(metadata[key], key, minimum=1, maximum=2**32 - 1, integer=True)
    object_fields(data["timestamps"], ("convention", "source", "fallback_events"), "timestamps")
    require(isinstance(data["timestamps"]["fallback_events"], list), "fallback_events must be an array")
    text(data["timestamps"]["convention"], "timestamp convention", nonempty=True)
    text(data["timestamps"]["source"], "timestamp source", 64, True)
    for key in ("environment", "parameters", "durations_seconds", "ocr_engine"):
        object_fields(data[key], (), key)
    object_fields(data["environment"], ("python", "interpreter", "packages", "cv2_version"), "environment")
    require(isinstance(data["environment"]["packages"], dict), "packages must be an object")
    object_fields(data["parameters"], ("interval_seconds", "sample_fps", "sample_interval_seconds", "quality_measurement_width"), "parameters")
    for key in ("interval_seconds", "sample_fps", "sample_interval_seconds", "quality_measurement_width"):
        number(data["parameters"][key], f"parameters.{key}")
        require(data["parameters"][key] > 0, f"parameters.{key} must be positive")
    for key, value in data["durations_seconds"].items():
        number(value, f"durations_seconds.{key}")
    object_fields(data["ocr_engine"], ("configuration", "models", "score_meaning", "initialization_seconds"), "ocr_engine")
    require(isinstance(data["ocr_engine"]["configuration"], dict), "OCR configuration must be an object")
    require(isinstance(data["ocr_engine"]["models"], list) and data["ocr_engine"]["models"], "OCR models must be a nonempty array")
    for model in data["ocr_engine"]["models"]:
        object_fields(model, ("stage", "name", "sha256", "configured_language", "session_providers"), "OCR model")
        for key in ("stage", "name", "configured_language"):
            text(model[key], f"model.{key}", nonempty=True)
        require(bool(HASH.fullmatch(str(model["sha256"]))), "Invalid model SHA-256")
        require(isinstance(model["session_providers"], list) and all(isinstance(x, str) for x in model["session_providers"]), "Invalid model providers")
    number(data["ocr_engine"]["initialization_seconds"], "OCR initialization seconds")
    number(data["ocr_engine_instances"], "ocr_engine_instances", minimum=1, maximum=MAX_UINT, integer=True)

    require(isinstance(data["frames"], list) and data["frames"], "Run must contain selected frames")
    frames, identities, indices = [], set(), set()
    previous_hash = None
    for frame in data["frames"]:
        object_fields(frame, (
            "id", "frame_index", "video_relative_time_seconds", "timestamp_source",
            "interval_start_video_seconds", "interval_end_video_seconds", "image_path",
            "width", "height", "sharpness", "brightness", "dhash_hex",
            "dhash_distance_from_previous_selected", "ocr"), "frame")
        require(isinstance(frame["id"], str) and bool(FRAME_ID.fullmatch(frame["id"])), "Invalid frame identity")
        require(frame["id"] not in identities, f"Duplicate frame identity: {frame['id']}")
        identities.add(frame["id"])
        number(frame["frame_index"], "frame_index", maximum=MAX_UINT, integer=True)
        require(frame["frame_index"] not in indices, "Duplicate frame index within run")
        indices.add(frame["frame_index"])
        for key in ("video_relative_time_seconds", "interval_start_video_seconds", "interval_end_video_seconds", "sharpness"):
            number(frame[key], key)
        require(frame["interval_start_video_seconds"] <= frame["video_relative_time_seconds"] < frame["interval_end_video_seconds"], "Frame timestamp is outside its interval")
        number(frame["brightness"], "brightness", maximum=255)
        for key in ("width", "height"):
            number(frame[key], key, minimum=1, maximum=2**32 - 1, integer=True)
        text(frame["timestamp_source"], "frame timestamp_source", 64, True)
        require(frame["timestamp_source"].isascii(), "frame timestamp_source must be ASCII")
        text(frame["image_path"], "image_path", nonempty=True)
        relative = Path(frame["image_path"])
        require(not (relative.is_absolute() or relative.drive or relative.root), "Frame image path must be run-relative")
        image = (path.parent / relative).resolve()
        require(image.is_relative_to(path.parent), "Frame image path escapes its run folder")
        require(image.is_relative_to(project_root), "Frame image path escapes the project directory")
        require(image.is_file() and image.stat().st_size > 0, f"Missing or empty frame image: {image}")
        image_relative = image.relative_to(project_root).as_posix()
        text(image_relative, "project-relative image path", 1024)
        require(isinstance(frame["dhash_hex"], str) and bool(re.fullmatch(r"[0-9a-f]{16}", frame["dhash_hex"])), "Invalid 64-bit dHash")
        current_hash = int(frame["dhash_hex"], 16)
        distance = frame["dhash_distance_from_previous_selected"]
        number(distance, "dHash distance", maximum=64, integer=True, nullable=True)
        expected_distance = (current_hash ^ previous_hash).bit_count() if previous_hash is not None else None
        require(distance == expected_distance, "dHash distance does not match the saved observation order")
        previous_hash = current_hash
        ocr = frame["ocr"]
        object_fields(ocr, ("status", "raw_text", "regions", "model_scores", "inference_seconds", "error"), "frame OCR")
        require(ocr["status"] in ("ok", "empty"), "Completed run contains failed or unprocessed OCR")
        text(ocr["raw_text"], "recognized text")
        require(ocr["error"] is None, "Successful OCR contains an error")
        number(ocr["inference_seconds"], "inference_seconds")
        require(isinstance(ocr["regions"], list) and isinstance(ocr["model_scores"], list), "OCR regions/scores must be arrays")
        require(len(ocr["regions"]) == len(ocr["model_scores"]), "OCR region/score length mismatch")
        for region, score in zip(ocr["regions"], ocr["model_scores"]):
            object_fields(region, ("text", "bounding_box", "model_score"), "OCR region")
            text(region["text"], "region recognized text")
            number(score, "model score", maximum=1)
            number(region["model_score"], "region model score", maximum=1)
            require(score == region["model_score"], "OCR model scores disagree")
            box = region["bounding_box"]
            require(isinstance(box, list) and len(box) == 4, "Region box must have four points")
            for point in box:
                require(isinstance(point, list) and len(point) == 2, "Region point must have two coordinates")
                for coordinate in point:
                    number(coordinate, "bounding-box coordinate", minimum=-1e308)
        require(ocr["raw_text"] == "\n".join(region["text"] for region in ocr["regions"]), "Raw text does not preserve returned region order")
        require((ocr["status"] == "empty") == (not ocr["regions"]), "OCR status disagrees with detections")
        frames.append(dict(frame, image_project_path=image_relative))

    counts = data["counts"]
    object_fields(counts, ("decoded", "sampled", "selected", "successful_ocr", "empty_ocr", "failed_ocr", "not_processed_ocr"), "counts")
    for key, value in counts.items():
        number(value, f"counts.{key}", maximum=MAX_UINT, integer=True)
    require(counts["decoded"] >= counts["sampled"] >= counts["selected"] == len(frames), "Decoded/sampled/selected counts disagree")
    require(max(indices) < counts["decoded"], "Frame index exceeds decoded frame count")
    require(counts["successful_ocr"] == len(frames) and counts["failed_ocr"] == counts["not_processed_ocr"] == 0, "Completed OCR counts disagree")
    require(counts["empty_ocr"] == sum(frame["ocr"]["status"] == "empty" for frame in frames), "Empty OCR count disagrees")
    results_relative = path.relative_to(project_root).as_posix()
    text(results_relative, "project-relative results path", 1024)
    return ValidatedRun(path.parent.name, hashlib.sha256(raw).hexdigest(), results_relative,
                        source_relative, started, finished, data, frames)
