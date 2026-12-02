"""Bounded processing of consented, redacted frames offered by the native JPEG relay."""
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass, field
from io import BytesIO
import threading
import time
from uuid import uuid4

from live_memory import MemoryFailure, iso
from live_ocr import MAX_UPLOAD, LiveOCRError
from stream_objects import MODEL_NAME

SAMPLE_SECONDS = 12
WINDOW_CANDIDATES = 12
WINDOW_SAVE_LIMIT = 3
WINDOW_INFERENCE_LIMIT = 5
MAX_PENDING_SECONDS = 25
MAX_ARCHIVE_JOB_SECONDS = 25
MIN_SHARPNESS = 35
RECENT_SIGNATURES = 12


@dataclass
class ArchiveRun:
    client: str
    memory_state: object
    generation: int
    share: str | None = None
    epoch: int = 0
    received: int = 0
    saved: int = 0
    skipped: int = 0
    error: str | None = None
    last_skip: str | None = None
    state: str = "waiting"
    window_end: float = 0
    next_candidate: float = 0
    signatures: list = field(default_factory=list)


@dataclass(frozen=True)
class Candidate:
    run: ArchiveRun
    share: str
    epoch: int
    image: bytes
    received: object
    captured: object
    offered: float


def frame_quality(jpeg):
    """Measure incoming pixels locally at a bounded comparison resolution."""
    import numpy as np
    from PIL import Image

    with Image.open(BytesIO(jpeg)) as image:
        if image.format != "JPEG" or max(image.size) > 640 or image.width * image.height > 640 * 480:
            raise ValueError("Unexpected native JPEG shape")
        grayscale = image.convert("L")
        grayscale.thumbnail((320, 320), Image.Resampling.BOX)
        pixels = np.asarray(grayscale, dtype=np.float32)
        if min(pixels.shape) < 3:
            raise ValueError("Native JPEG is too small")
        center = pixels[1:-1, 1:-1]
        laplacian = pixels[:-2, 1:-1] + pixels[2:, 1:-1] + pixels[1:-1, :-2] + pixels[1:-1, 2:] - 4 * center
        tiny = np.asarray(grayscale.resize((9, 8), Image.Resampling.BOX), dtype=np.uint8)
        dhash = int.from_bytes(np.packbits(tiny[:, :-1] > tiny[:, 1:]).tobytes(), "big")
        detail = np.asarray(grayscale.resize((32, 32), Image.Resampling.BOX), dtype=np.int16)
        return float(laplacian.var()), float(pixels.mean()), dhash, detail


class StreamMemory:
    """Rank one bounded burst while the relay collects the next, without blocking video."""

    def __init__(self, memory, ocr, priority, on_saved=None, *, detector=None, sample_seconds=SAMPLE_SECONDS):
        self.memory = memory
        self.ocr = ocr
        self.priority = priority
        self.on_saved = on_saved
        self.detector = detector
        check = getattr(ocr, "archive_ready", None)
        self.ocr_available = bool(detector is not None or check is not None and check())
        self.sample_seconds = sample_seconds
        self.condition = threading.Condition(threading.RLock())
        self.run = None
        self.consent_revision = 0
        self.pending = None
        self.worker = None
        self.closed = False

    def available(self):
        return self.memory().store is not None and self.ocr_available

    def _status(self, client, available):
        candidate = self.run
        run = candidate if candidate is not None and candidate.client == client else None
        return {
            "available": available and not self.closed,
            "enabled": run is not None and not self.closed,
            "state": run.state if run else "off" if available and not self.closed else "unavailable",
            "received": run.received if run else 0,
            "saved": run.saved if run else 0,
            "skipped": run.skipped if run else 0,
            "last_error": run.error if run else None,
            "last_skip": run.last_skip if run else None,
            "retention_hours": self.memory().retention_hours,
        }

    def status(self, client):
        # Reads stay cheap for live event polling even while a selected frame commits.
        return self._status(client, self.available())

    def control(self, client, enabled, credential):
        if type(enabled) is not bool:
            raise MemoryFailure("stream_memory_input", "Remember live frames must be on or off.", 400)
        if not enabled:
            self.revoke(client)
            return self.status(client)
        available = self.available()
        if not available:
            raise MemoryFailure("stream_memory_unavailable", "Local stream memory needs MySQL, OCR, and the object detector.", 503)
        with self.condition:
            revision = self.consent_revision
        context = self.memory().visual_context(client, credential)
        if context is None:
            raise MemoryFailure("consent_required", "Enable saving captures before remembering live frames.", 403)
        memory_state, generation = context
        with self.condition:
            if self.closed:
                raise MemoryFailure("stream_memory_unavailable", "The server is shutting down.", 503)
            if revision != self.consent_revision:
                raise MemoryFailure("consent_required", "Live frame saving consent changed. Enable it again to resume.", 409)
            current = self.run
            if current is None or current.client != client or current.memory_state is not memory_state or current.generation != generation or current.error:
                self.run = ArchiveRun(client, memory_state, generation)
                self.pending = None
            return self._status(client, available)

    def offer(self, client, share, jpeg, received_at, captured_at=None):
        """Queue an accepted frame. Executes under the relay's lock and does no inference or I/O."""
        if not self.condition.acquire(blocking=False):
            return  # Inference and storage backpressure must never stall live video.
        try:
            run = self.run
            if self.closed or run is None or run.client != client or not jpeg or len(jpeg) > MAX_UPLOAD:
                return
            if run.share is None:
                run.share = share
                if not run.error:
                    run.state = "receiving"
            if run.share != share:
                return
            run.received += 1
            if run.error:
                return
            try:
                offset = (received_at - captured_at).total_seconds()
                if not -3 <= offset <= 30:
                    captured_at = received_at
            except (AttributeError, TypeError):
                captured_at = received_at
            offered = time.monotonic()
            if offered < run.next_candidate:
                return
            run.next_candidate = offered + self.sample_seconds / WINDOW_CANDIDATES
            if self.pending is None:
                self.pending = deque(maxlen=WINDOW_CANDIDATES)
                run.window_end = offered + self.sample_seconds
            self.pending.append(Candidate(run, share, run.epoch, jpeg, received_at, captured_at, offered))
            if self.worker is None:
                self.worker = threading.Thread(target=self._work, name="live-stream-memory", daemon=True)
                self.worker.start()
            self.condition.notify_all()
        finally:
            self.condition.release()

    def stop(self, client, share):
        with self.condition:
            run = self.run
            if run and run.client == client and run.share == share:
                self.pending = None
                run.epoch += 1
                run.share = None
                run.window_end = run.next_candidate = 0
                if not run.error:
                    run.state = "waiting"
                self.condition.notify_all()

    def revoke(self, client):
        with self.condition:
            self.consent_revision += 1
            if self.run and self.run.client == client:
                self.pending = None
                self.run = None
                self.condition.notify_all()

    def _current(self, frame):
        return not self.closed and self.run is frame.run and frame.run.share == frame.share and frame.run.epoch == frame.epoch

    @contextmanager
    def _commit_guard(self, frame):
        with self.condition:
            if not self._current(frame):
                raise MemoryFailure("cancelled", "The live share changed before the selected frame was saved.", 409)
            yield

    def _skip(self, frame, reason):
        with self.condition:
            if self._current(frame):
                frame.run.skipped += 1
                frame.run.last_skip = reason
                frame.run.state = "skipped"

    def _take(self):
        with self.condition:
            while not self.closed:
                if self.pending is None:
                    self.condition.wait()
                    continue
                run = self.pending[0].run
                delay = run.window_end - time.monotonic()
                if delay > 0:
                    self.condition.wait(delay)
                    continue
                frames, self.pending = self.pending, None
                run.state = "analyzing"
                return frames
            return None

    def _work(self):
        while frames := self._take():
            try:
                self._select_window(frames)
            except Exception:
                self._pause(frames[0], "analysis_failed")

    def _select_window(self, frames):
        import numpy as np

        first = frames[0]
        ranked = []
        for frame in frames:
            if not self._current(frame):
                return
            if time.monotonic() - frame.offered >= MAX_PENDING_SECONDS:
                self._skip(frame, "stale")
                continue
            try:
                quality = frame_quality(frame.image)
            except (ValueError, OSError):
                self._skip(frame, "invalid_frame")
                continue
            sharpness, brightness, _, _ = quality
            if sharpness < MIN_SHARPNESS or not 20 <= brightness <= 235:
                self._skip(frame, "poor_quality")
                continue
            score = sharpness * (1 - abs(brightness - 127.5) / 255)
            ranked.append((score, frame.offered, frame, quality))

        ranked.sort(key=lambda item: item[:2], reverse=True)
        attempts = saved = 0
        checked = []
        for _, _, frame, quality in ranked:
            if not self._current(first) or saved >= WINDOW_SAVE_LIMIT or attempts >= WINDOW_INFERENCE_LIMIT:
                break
            if time.monotonic() - frame.offered >= MAX_PENDING_SECONDS:
                self._skip(frame, "stale")
                continue
            _, _, dhash, detail = quality
            # Test both shape and pixels so two distinct signs can share a perceptual hash.
            if any((dhash ^ previous_hash).bit_count() <= 4 and float(np.abs(detail - previous_detail).mean()) <= 2
                   for previous_hash, previous_detail in frame.run.signatures + checked):
                self._skip(frame, "duplicate")
                continue
            checked.append((dhash, detail))
            attempts += 1
            try:
                if self._analyze(frame, quality, len(frames)):
                    saved += 1
            except (MemoryFailure, LiveOCRError) as error:
                if error.code in ("busy", "auto_busy"):
                    self._skip(frame, "manual_priority")
                elif error.code != "cancelled":
                    self._pause(frame, error.code)
                break
            except Exception:
                # Worker failures must never stop the relay or expose frame content.
                self._pause(frame, "analysis_failed")
                break

    def _pause(self, frame, code):
        with self.condition:
            if self._current(frame):
                self.pending = None
                frame.run.state = "paused"
                frame.run.error = code

    def _analyze(self, frame, quality, window_candidates):
        sharpness, brightness, dhash, detail = quality
        memory = self.memory()
        observation = str(uuid4())
        context = memory.context(frame.run.client, frame.run.generation, observation, iso(frame.captured))
        if context is None or context[0] is not frame.run.memory_state:
            raise MemoryFailure("memory_changed", "Saving live frames stopped because memory consent changed.", 409)
        # Manual answers and OCR get priority. Stream jobs never wait for the inference slot.
        with self.priority.automatic_job():
            with self._commit_guard(frame):
                pass
            deadline = time.monotonic() + MAX_ARCHIVE_JOB_SECONDS
            if self.detector is None:
                result = self.ocr.analyze_archive(frame.image, deadline)
                objects = result.get("archive_objects")
            else:
                result = self.ocr.execute(lambda: frame.image, "image/jpeg", deadline)
                objects = self.detector(frame.image)
        if not isinstance(objects, list):
            raise LiveOCRError(502, "object_failed", "Local object detection returned invalid observations.")
        if not (result.get("raw_text") or "").strip() and not objects:
            self._skip(frame, "no_evidence")
            return False
        capture_source = "phone_clock_untrusted" if frame.captured != frame.received else "server_receipt"
        report = {**result, "worker": {
            **result.get("worker", {}),
            "capture_source": "automatic",
            "transport": "native_live_jpeg",
            "capture_time_source": capture_source,
            "object_detector": MODEL_NAME,
            "selection": {"sharpness": round(sharpness, 2), "brightness": round(brightness, 2), "dhash": f"{dhash:016x}", "window_candidates": window_candidates},
        }}
        memory.save_stream_frame(frame.run.client, context, frame.image, report, frame.received, objects,
                                 MODEL_NAME, lambda: self._commit_guard(frame))
        with self.condition:
            if self._current(frame):
                frame.run.saved += 1
                frame.run.state = "saved"
                frame.run.signatures.append((dhash, detail))
                frame.run.signatures = frame.run.signatures[-RECENT_SIGNATURES:]
        if self.on_saved:
            try:
                self.on_saved(frame.run.client)
            except Exception:
                pass  # Index/dashboard refresh cannot change the committed observation.
        return True

    def close(self):
        with self.condition:
            self.closed = True
            self.pending = None
            self.run = None
            worker = self.worker
            self.condition.notify_all()
        if worker is not None:
            worker.join(2)
