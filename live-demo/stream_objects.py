"""Contract shared by the local stream frame detector and its server-side caller."""
import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "models/objects"
PROFILE = ROOT / "profile.json"
MODEL_NAME = "YOLOE-26n indoor 384 (local)"


def model_path():
    return Path(os.environ.get("ORAYA_YOLOE_MODEL", ROOT / "oraya-yoloe.onnx"))


def configured():
    return model_path().is_file() and PROFILE.is_file()


class LocalObjectDetector:
    """Run the same pinned model export as native Oraya, with bounded CPU threads."""

    def __init__(self):
        import onnxruntime

        profile = json.loads(PROFILE.read_text(encoding="utf-8"))
        path = model_path()
        with path.open("rb") as model:
            if hashlib.file_digest(model, "sha256").hexdigest() != profile["sha256"]:
                raise ValueError("Unexpected local object model checksum")
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self.session = onnxruntime.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])
        self.profile = profile

    def detect(self, image):
        import cv2
        import numpy as np

        rgb = np.asarray(image.convert("RGB"))
        height, width = rgb.shape[:2]
        size = self.profile["size"]
        scale = min(size / width, size / height)
        scaled_width, scaled_height = max(1, int(width * scale + .5)), max(1, int(height * scale + .5))
        x, y = (size - scaled_width) // 2, (size - scaled_height) // 2
        box = np.full((size, size, 3), 114, dtype=np.uint8)
        box[y:y + scaled_height, x:x + scaled_width] = cv2.resize(
            rgb, (scaled_width, scaled_height), interpolation=cv2.INTER_LINEAR,
        )
        tensor = np.ascontiguousarray(box.transpose(2, 0, 1)[None], dtype=np.float32) / 255
        rows, = self.session.run([self.profile["output"]], {"images": tensor})
        labels = self.profile["labels"]
        observations = []
        seen = set()
        for row in sorted(rows[0], key=lambda row: float(row[4]), reverse=True):
            if not np.isfinite(row[:6]).all() or not .30 <= float(row[4]) <= 1:
                continue
            label = int(row[5])
            if not 0 <= label < len(labels) or label != row[5]:
                continue
            name = labels[label]
            # A generic person label adds no scene evidence here. The archived image has already been redacted.
            if name == "person":
                continue
            left, top, right, bottom = np.clip(
                (row[:4] - [x, y, x, y]) / [scaled_width, scaled_height, scaled_width, scaled_height], 0, 1,
            )
            if right <= left or bottom <= top:
                continue
            center = (left + right) / 2
            location = "left of image" if center < 1 / 3 else "right of image" if center > 2 / 3 else "center of image"
            key = name, location
            if key in seen:
                continue
            seen.add(key)
            detail = "Possible object from one local YOLOE detection." if float(row[4]) < .50 else "Object detected in one frame by local YOLOE."
            observations.append({"object": name, "location": location, "evidence": detail})
            if len(observations) == 12:
                break
        return observations
