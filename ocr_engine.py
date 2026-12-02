"""Reusable CPU RapidOCR wrapper. Importing this module does not load models."""

import hashlib
import math
import os
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np
import onnxruntime as ort
from omegaconf import OmegaConf
from rapidocr import RapidOCR
from rapidocr.inference_engine.base import FileInfo, InferSession
from rapidocr.utils.output import RapidOCROutput
from rapidocr.utils.typings import EngineType

from benchmark_rapidocr import describe_error, json_value


class OCREngine:
    """Initialize once, then read original color images sequentially."""

    def __init__(self):
        start = perf_counter()
        if "CPUExecutionProvider" not in ort.get_available_providers():
            raise RuntimeError("CPUExecutionProvider is unavailable")
        params = {f"{stage}.engine_type": EngineType.ONNXRUNTIME for stage in ("Det", "Cls", "Rec")}
        if os.environ.get("ORAYA_OCR_MODEL_DIR"):
            params["Global.model_root_dir"] = str(Path(os.environ["ORAYA_OCR_MODEL_DIR"]).resolve())
        params.update({f"EngineConfig.onnxruntime.use_{name}": False
                       for name in ("cuda", "dml", "cann", "coreml")})
        self._engine = RapidOCR(params=params)
        self.details = {
            "configuration": json_value(OmegaConf.to_container(self._engine.cfg, resolve=True)),
            "models": [],
            "score_meaning": "Recognition model scores, not probabilities of correctness",
            "initialization_seconds": None,
            "initialization_includes_downloads": False,
            "initialization_scope": "Engine construction, checksum verification, and model/session loading; no inference",
        }
        # These are the same inspected lazy-load hooks used by the successful
        # RapidOCR 3.10.0 benchmark. Loading here keeps it out of inference timing.
        loaders = (self._engine._load_det_model, self._engine._load_cls_model, self._engine._load_rec_model)
        for stage, loader in zip(("Det", "Cls", "Rec"), loaders):
            cfg = self._engine.cfg[stage]
            info = InferSession.get_model_url(FileInfo(
                cfg.engine_type, cfg.ocr_version, cfg.task_type, cfg.lang_type, cfg.model_type))
            path = Path(self._engine.cfg.Global.model_root_dir) / Path(info["model_dir"]).name
            cached_valid = False
            if path.is_file():
                with path.open("rb") as source:
                    cached_valid = hashlib.file_digest(source, "sha256").hexdigest() == info["SHA256"]
            component = loader()  # Native downloader makes one attempt if cache is missing/invalid.
            providers = component.session.session.get_providers()
            if providers != ["CPUExecutionProvider"]:
                raise RuntimeError(f"Unexpected providers for {stage}: {providers}")
            self.details["models"].append({
                "stage": stage, "name": path.name, "path": str(path),
                "sha256": info["SHA256"], "download_url": info["model_dir"],
                "configured_language": json_value(cfg.lang_type),
                "supported_language_codes": RapidOCR.list_supported_langs(cfg.task_type, cfg.ocr_version, cfg.model_type),
                "session_providers": providers, "cache_checksum_valid": cached_valid,
                "downloaded": not cached_valid,
            })
        self.details["initialization_includes_downloads"] = any(model["downloaded"] for model in self.details["models"])
        self.details["initialization_seconds"] = perf_counter() - start

    def read_image(self, image_path):
        """Return status ok/empty/error; raw text and regions retain engine order.

        Inference time excludes disk decoding and result serialization. An image
        decoding error has no inference duration; an inference error does.
        """
        result = {"status": "error", "raw_text": None, "regions": [],
                  "model_scores": [], "inference_seconds": None, "error": None}
        try:
            path = Path(image_path)
            if not path.is_file():
                raise FileNotFoundError(f"Image not found: {path}")
            frame = cv2.imread(str(path), cv2.IMREAD_COLOR)
            if frame is None or frame.size == 0:
                raise OSError(f"Cannot decode image: {path}")
            start = perf_counter()
            try:
                output = self._engine(frame)
            finally:
                result["inference_seconds"] = perf_counter() - start
            if not isinstance(output, RapidOCROutput):
                raise ValueError("OCR did not return a combined detection/recognition result")
            if output.txts is None or len(output.txts) == 0:
                if output.boxes is not None and len(output.boxes):
                    raise ValueError("OCR returned boxes without recognition results")
                result.update(status="empty", raw_text="")
                return result
            if output.boxes is None or output.scores is None:
                raise ValueError("OCR returned text without boxes or scores")
            if not (len(output.txts) == len(output.boxes) == len(output.scores)):
                raise ValueError("OCR returned inconsistent region lengths")
            regions = []
            for text, box, score in zip(output.txts, output.boxes, output.scores):
                box = np.asarray(box, dtype=float)
                if box.shape != (4, 2) or not np.isfinite(box).all() or not math.isfinite(float(score)):
                    raise ValueError("OCR returned invalid region coordinates or model score")
                regions.append({"text": text, "bounding_box": box.tolist(), "model_score": float(score)})
            result.update(status="ok", raw_text="\n".join(output.txts), regions=regions,
                          model_scores=[region["model_score"] for region in regions])
        except Exception as error:
            result["error"] = {"type": type(error).__name__, "message": describe_error(error)}
        return result
