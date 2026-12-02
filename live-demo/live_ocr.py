"""Bounded local subprocess bridge. The HTTPS server never imports OCR packages."""

import json
import os
import queue
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parent
MAX_UPLOAD = 2 * 1024 * 1024
MAX_SIDE = 4096
MAX_PIXELS = 4_000_000
REQUEST_SECONDS = 30
MAX_RESPONSE = 1024 * 1024


class LiveOCRError(Exception):
    def __init__(self, status, code, message, details=None):
        self.status, self.code, self.message = status, code, message
        self.details = details or {}
        super().__init__(message)


class OCRService:
    """One worker, one in-flight job, no waiting work queue. Starts lazily.

    Only small JSON control messages travel over pipes. The parent writes each
    bounded upload into its own private temp directory, and both sides remove
    the file. Termination/timeout cleans up the directory after the worker exits.
    """

    def __init__(self, python=None, script=None):
        self.python = Path(python or os.environ.get("ORAYA_OCR_PYTHON", ROOT.parent / ".venv-ocr/Scripts/python.exe"))
        self.script = Path(script or ROOT / "ocr_worker.py")
        self.gate = threading.Lock()
        self.state_lock = threading.Lock()
        self.process = None
        self.reader = None
        self.replies = None
        self.temporary = None
        self.details = None
        self.closed = False

    @staticmethod
    def read_replies(process, replies):
        try:
            while True:
                line = process.stdout.readline(MAX_RESPONSE + 1)
                if not line or len(line) > MAX_RESPONSE or not line.endswith(b"\n"):
                    raise ValueError("Worker output ended or exceeded limit")
                reply = json.loads(line)
                if not isinstance(reply, dict):
                    raise ValueError("Invalid worker reply")
                replies.put_nowait(reply)
        except Exception:
            try:
                replies.put_nowait({"kind": "unavailable"})
            except queue.Full:
                pass

    def receive(self, deadline):
        try:
            reply = self.replies.get(timeout=max(0, deadline - time.monotonic()))
        except queue.Empty as error:
            raise LiveOCRError(504, "timeout", "Text reading timed out. Tap Read text to try a fresh image.") from error
        if reply.get("kind") in ("fatal", "unavailable"):
            raise LiveOCRError(503, "worker_unavailable", "The OCR worker is unavailable. Check the laptop OCR environment and cached models, then try again.")
        return reply

    def ensure_worker(self, deadline):
        with self.state_lock:
            if self.closed:
                raise LiveOCRError(503, "server_stopping", "The laptop server is stopping.")
            if self.process is None:
                if not self.python.is_file():
                    raise LiveOCRError(503, "worker_unavailable", "The OCR worker interpreter is missing. Check the server deployment, then retry.")
                self.temporary = tempfile.TemporaryDirectory(prefix="oraya_live_ocr_")
                self.replies = queue.Queue(maxsize=2)
                try:
                    self.process = subprocess.Popen(
                        [str(self.python), "-B", "-u", str(self.script), "--snapshot-dir", self.temporary.name],
                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    )
                except OSError:
                    self.temporary.cleanup()
                    self.temporary = None
                    raise LiveOCRError(503, "worker_unavailable", "The laptop could not launch its OCR worker.")
                self.reader = threading.Thread(target=self.read_replies, args=(self.process, self.replies), daemon=True)
                self.reader.start()
            needs_ready = self.details is None
        if needs_ready:
            reply = self.receive(deadline)
            if reply.get("kind") != "ready":
                raise LiveOCRError(503, "worker_unavailable", "The OCR worker did not initialize correctly.")
            self.details = reply["details"]

    def discard_worker(self):
        with self.state_lock:
            process, reader, temporary = self.process, self.reader, self.temporary
            self.process = self.reader = self.temporary = self.replies = self.details = None
            if process is not None:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=2)
                for pipe in (process.stdin, process.stdout):
                    if pipe:
                        pipe.close()
            if reader is not None:
                reader.join(timeout=1)
            if temporary is not None:
                temporary.cleanup()

    def archive_ready(self):
        from stream_objects import configured
        return self.python.is_file() and configured()

    def analyze_archive(self, image, deadline):
        return self.execute(lambda: image, "image/jpeg", deadline, archive=True)

    def execute(self, read_snapshot, content_type, deadline, *, archive=False):
        """Reserve before reading the HTTP body; duplicate jobs cannot accumulate."""
        if not self.gate.acquire(blocking=False):
            raise LiveOCRError(429, "busy", "Another text read is still finishing. Wait a moment, then tap Read text again.")
        snapshot = None
        start = time.monotonic()
        try:
            try:
                image = read_snapshot()
            except TimeoutError as error:
                raise LiveOCRError(408, "upload_timeout", "Snapshot upload timed out. Check Wi-Fi and try again.") from error
            except OSError as error:
                raise LiveOCRError(400, "upload_interrupted", "Snapshot upload was interrupted. Tap Read text to capture again.") from error
            if not image or len(image) > MAX_UPLOAD:
                raise LiveOCRError(413, "upload_limit", "Snapshot exceeds the 2 MiB upload limit.")
            self.ensure_worker(deadline)
            suffix = ".jpg" if content_type == "image/jpeg" else ".png"
            snapshot = Path(self.temporary.name) / ("snapshot-" + uuid4().hex + suffix)
            snapshot.write_bytes(image)
            if time.monotonic() >= deadline:
                raise LiveOCRError(504, "timeout", "Text reading timed out. Tap Read text to try again.")
            message = {"filename": snapshot.name}
            if archive:
                message["archive"] = True
            self.process.stdin.write((json.dumps(message) + "\n").encode())
            self.process.stdin.flush()
            reply = self.receive(deadline)
            if reply.get("kind") != "result":
                raise LiveOCRError(502, "worker_failed", "The OCR worker returned an invalid response.")
            if "error" in reply:
                error = reply["error"]
                raise LiveOCRError(error["status"], error["code"], error["message"], error.get("details"))
            result = reply["result"]
            result["worker"] = self.details
            result["request_seconds"] = time.monotonic() - start
            return result
        except LiveOCRError as error:
            if error.code in ("timeout", "worker_unavailable", "worker_failed", "server_stopping"):
                self.discard_worker()
            raise
        except Exception as error:
            self.discard_worker()
            raise LiveOCRError(503, "worker_failed", "Text reading failed on the laptop. Tap Read text to try again.") from error
        finally:
            if snapshot is not None:
                snapshot.unlink(missing_ok=True)
            self.gate.release()

    def close(self):
        with self.state_lock:
            self.closed = True
        self.discard_worker()
