"""Private stdio OCR worker launched only by server.py with .venv-ocr Python."""

import argparse
import contextlib
import hashlib
import json
import os
import re
import sys
from pathlib import Path

from live_ocr import MAX_PIXELS, MAX_SIDE


class SnapshotError(Exception):
    def __init__(self, status, code, message, details=None):
        self.status, self.code, self.message = status, code, message
        self.details = details or {}


def process_snapshot(engine, directory, filename, observe=None):
    from PIL import Image, UnidentifiedImageError

    if not isinstance(filename, str) or not re.fullmatch(r"snapshot-[0-9a-f]{32}\.(jpg|png)", filename):
        raise SnapshotError(400, "invalid_snapshot", "Invalid snapshot reference.")
    path = (directory / filename).resolve()
    if not path.is_relative_to(directory.resolve()):
        raise SnapshotError(400, "invalid_snapshot", "Invalid snapshot reference.")
    try:
        try:
            with Image.open(path) as image:
                width, height = image.size
                if not 0 < width <= MAX_SIDE or not 0 < height <= MAX_SIDE or width * height > MAX_PIXELS:
                    raise SnapshotError(413, "dimensions", "Snapshot dimensions exceed 4096 pixels per side or 4 million pixels total.")
                if image.format not in ("JPEG", "PNG") or getattr(image, "n_frames", 1) != 1:
                    raise SnapshotError(415, "image_format", "Send one JPEG or PNG camera image.")
                image.load()  # Decode only after checking header dimensions.
                objects = observe(image) if observe is not None else None
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
            raise SnapshotError(422, "invalid_image", "The snapshot could not be decoded. Tap Read text to capture another image.") from error
        result = engine.read_image(path)
        result["decoded_image"] = {"width": width, "height": height}
        if objects is not None:
            result["archive_objects"] = objects
        if result["status"] not in ("ok", "empty"):
            raise SnapshotError(502, "inference_failed", "Text recognition failed on the laptop. Hold the camera steady and try again.",
                                {"decoded_image": result["decoded_image"], "inference_seconds": result.get("inference_seconds")})
        return result
    finally:
        path.unlink(missing_ok=True)


def check_cached_models():
    """Do not unexpectedly download models during a local Read text action."""
    import rapidocr
    from rapidocr.inference_engine.base import FileInfo, InferSession
    from rapidocr.utils.parse_parameters import ParseParams

    package = Path(rapidocr.__file__).parent
    model_root = Path(os.environ.get("ORAYA_OCR_MODEL_DIR", package / "models")).resolve()
    config = ParseParams.load(package / "config.yaml")
    for stage in ("Det", "Cls", "Rec"):
        cfg = config[stage]
        info = InferSession.get_model_url(FileInfo(cfg.engine_type, cfg.ocr_version, cfg.task_type, cfg.lang_type, cfg.model_type))
        path = model_root / Path(info["model_dir"]).name
        with path.open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != info["SHA256"]:
                raise ValueError("Cached model checksum mismatch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot-dir", required=True, type=Path)
    args = parser.parse_args()
    directory = args.snapshot_dir.resolve()
    protocol = sys.stdout.buffer

    def reply(message):
        protocol.write((json.dumps(message, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8"))
        protocol.flush()

    # Library logs are isolated from the protocol and discarded by the parent.
    # Raw recognized text is sent only in the result, never printed to a log.
    with contextlib.redirect_stdout(sys.stderr):
        try:
            sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
            from ocr_engine import OCREngine
            check_cached_models()
            engine = OCREngine()
            reply({"kind": "ready", "details": {
                "id": os.getpid(), "initialization_seconds": engine.details["initialization_seconds"],
                "versions": {name: __import__("importlib.metadata", fromlist=["version"]).version(name) for name in ("rapidocr", "onnxruntime")},
                "models": [{"name": model["name"], "sha256": model["sha256"], "providers": model["session_providers"]}
                           for model in engine.details["models"]],
            }})
        except Exception:
            reply({"kind": "fatal"})
            return 1
        detector = None

        def observe(image):
            nonlocal detector
            if detector is None:
                try:
                    from stream_objects import LocalObjectDetector
                    detector = LocalObjectDetector()
                except Exception as error:
                    raise SnapshotError(503, "object_unavailable", "Local object detection could not start.") from error
            try:
                return detector.detect(image)
            except Exception as error:
                raise SnapshotError(502, "object_failed", "Local object detection did not complete.") from error

        try:
            while line := sys.stdin.buffer.readline(1025):
                if len(line) > 1024 or not line.endswith(b"\n"):
                    return 1
                try:
                    message = json.loads(line)
                    result = process_snapshot(engine, directory, message["filename"], observe if message.get("archive") is True else None)
                    reply({"kind": "result", "result": result})
                except SnapshotError as error:
                    reply({"kind": "result", "error": {"status": error.status, "code": error.code, "message": error.message, "details": error.details}})
                except Exception:
                    reply({"kind": "result", "error": {"status": 502, "code": "inference_failed", "message": "Text recognition failed on the laptop. Try a fresh image."}})
        finally:
            # Also clean snapshots after parent-pipe EOF, including a parent
            # process terminated without its normal server_close() handler.
            for path in directory.glob("snapshot-*"):
                if path.is_file():
                    path.unlink(missing_ok=True)
            try:
                directory.rmdir()
            except OSError:
                pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
