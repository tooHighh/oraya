"""Local HTTPS/WebRTC signaling for exactly one phone and one viewer. No dependencies."""

from collections import deque
import base64
import binascii
from io import BytesIO
from PIL import Image
import argparse
import hashlib
import hmac
from automatic_live import AutomaticAccess,InferencePriority
from dashboard_access import DashboardAccess,DashboardError
from stream_memory import StreamMemory
from semantic_service import SemanticService
from semantic_contract import SemanticError
from datetime import datetime, timezone
from html import escape
import ipaddress
import json
import logging
import os
import secrets
import re
import ssl
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs, quote

from live_ocr import OCRService, LiveOCRError, MAX_UPLOAD, REQUEST_SECONDS
from live_memory import MemoryManager, MySQLMemoryStore, MemoryFailure, COOKIE_NAME, now as memory_now
from http.cookies import SimpleCookie, CookieError
from urllib.parse import unquote
from live_capture import camera_upload
from visual_answering import VISUAL_INTENT_PROMPTS, VisualService, VisualError
from openai_visual import OpenAIProvider
from gemini_visual import Settings, GeminiProvider
from hosted_access import HostedAccess
from history_answering import HistoryAnswerService

ROOT = Path(__file__).resolve().parent
STATIC = {"/face_privacy.js":"face_privacy.js", "/history_answers.js":"history_answers.js", "/semantic_ui.js":"semantic_ui.js","/dashboard.js":"dashboard.js","/automatic_ocr.js":"automatic_ocr.js", "/frame_selection.js":"frame_selection.js", "/translations.js":"translations.js", "/i18n.js":"i18n.js", "/intents.js":"intents.js", "/phone": "phone.html", "/viewer": "viewer.html", "/app.js": "app.js", "/speech.js": "speech.js", "/style.css": "style.css", "/service-worker.js":"service-worker.js", "/icons/oraya-180.png":"icons/oraya-180.png", "/icons/oraya-192.png":"icons/oraya-192.png", "/icons/oraya-512.png":"icons/oraya-512.png"}
FACE_PRIVACY_ASSETS = ("vision_bundle.mjs", "vision_wasm_internal.js", "vision_wasm_internal.wasm", "vision_wasm_nosimd_internal.js", "vision_wasm_nosimd_internal.wasm", "blaze_face_short_range.tflite", "LICENSE.txt", "BLAZEFACE-LICENSE.txt")
STATIC.update({"/face-privacy-assets/" + name: "face-privacy-assets/" + name for name in FACE_PRIVACY_ASSETS})
LEASE_SECONDS = 8
NATIVE_SHARE_LEASE_SECONDS = 12
JPEG_MAX_BYTES = 160 * 1024
JPEG_MAX_REQUEST = 4 * ((JPEG_MAX_BYTES + 2) // 3) + 512
JPEG_FRAME_TTL = 3
SHARE_ID = re.compile(r"[a-f0-9-]{36}\Z")
NATIVE_IDLE_SECONDS = 30 * 60
LOGGER = logging.getLogger(__name__)
logging.getLogger("gemini_visual").setLevel(logging.INFO)
VISUAL_RESPONSE_HEADROOM = 2
VISUAL_TRACE_PATHS = frozenset(('/api/visual-answer', '/api/read-text', '/api/memory/save', '/api/memory/visual'))
VISUAL_PROVIDER_PATHS = frozenset(('/api/visual-config', '/api/visual-consent'))
DIAGNOSTIC_UUID = re.compile(r'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}\Z')


class SignalError(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message


class PhoneSessionError(SignalError):
    pass


class Room:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.clients = {}
        self.lock = threading.RLock()
        self.on_remove = lambda client: None
        self.on_viewer_remove = lambda client: None
        self.on_native_share_stop = lambda client, share: None
        self.on_native_frame = None
        self.stream_trace = deque(maxlen=48)
        self.trace_viewer = None
        self.frame_upload = threading.BoundedSemaphore()
        self.frame_download = threading.BoundedSemaphore()

    def expire(self):
        now = self.clock()
        for role, client in list(self.clients.items()):
            native = client["native"]
            if now - client["seen"] > (NATIVE_IDLE_SECONDS if native else LEASE_SECONDS):
                self.remove(role, 'phone_idle_expired' if native else 'viewer_lease_expired' if role == 'viewer' else 'phone_lease_expired')
                if native:
                    LOGGER.warning("Oraya native session expired after %d seconds idle.", int(now - client["seen"]))
            elif native and client.get("share_id") and now - client["share_seen"] > NATIVE_SHARE_LEASE_SECONDS:
                self.stop_native_share(client, 'native_share_lease_expired', 'Room.expire')

    def trace_stream(self, phone, event, trigger, reason=None, peer=None):
        stream = phone.get("share_id")
        if not isinstance(stream, str) or not DIAGNOSTIC_UUID.fullmatch(stream):
            return
        viewer = self.clients.get("viewer")
        if viewer and self.trace_viewer is None:
            self.trace_viewer = viewer["id"]
        row = {"at": int(time.time() * 1000), "side": "server", "stream": stream,
               "peer": peer or phone.get("trace_peer"), "event": event, "trigger": trigger,
               "reason": reason, "connection": None, "ice": None, "signaling": "room_active", "track": None}
        self.stream_trace.append(row)
        LOGGER.warning("oraya_stream_trace %s", json.dumps(row, separators=(",", ":")))

    def stop_native_share(self, phone, reason, trigger):
        share = phone.get("share_id")
        if not share:
            return
        self.trace_stream(phone, 'cleanup_called', trigger, reason)
        phone.pop('share_id', None)
        phone.pop('trace_peer', None)
        phone.pop('frame_transport', None)
        phone.pop('latest_frame', None)
        phone.pop('frame_sequence', None)
        phone.pop('frame_seen', None)
        phone["events"].clear()
        self.on_native_share_stop(phone["id"], share)
        viewer = self.clients.get("viewer")
        if viewer:
            # Discard old native offers and ICE if the viewer hasn't polled yet.
            viewer["events"] = [event for event in viewer["events"] if event["type"] not in ("offer", "candidate", "camera-stopped")]
            viewer["events"].append({"type": "camera-stopped"})

    def emit(self, role, event):
        client = self.clients.get(role)
        if client and (not client["native"] or client.get("share_id")):
            queue = client["events"]
            if len(queue) >= 256:
                raise SignalError(429, "Signaling queue full; reload both pages.")
            queue.append(event)

    def remove(self, role, reason='client_left'):
        removed = self.clients.pop(role, None)
        if removed:
            if role == "phone":
                if removed["native"]:
                    self.stop_native_share(removed, reason, 'Room.remove_phone')
                self.on_remove(removed["id"])
            else:
                self.on_viewer_remove(removed["id"])
                phone = self.clients.get("phone")
                if phone and phone["native"]:
                    self.stop_native_share(phone, reason, 'Room.remove_viewer')
            self.emit("viewer" if role == "phone" else "phone", {"type": "peer-left"})

    def client(self, client_id):
        self.expire()
        for role, client in self.clients.items():
            if client["id"] == client_id:
                client["seen"] = self.clock()
                return role, client
        raise SignalError(410, "Session expired; reconnect.")

    def join(self, role, *, native=False, recovery_cookie=None, local_viewer=False):
        with self.lock:
            self.expire()
            if role not in ("phone", "viewer"):
                raise SignalError(400, "Unknown role.")
            native = native and role == "phone"
            recovery_digest = None
            existing = self.clients.get(role)
            if existing:
                previous_digest = existing.get("recovery_digest")
                if native and existing["native"] and previous_digest and recovery_cookie and hmac.compare_digest(
                    previous_digest, hashlib.sha256(recovery_cookie.encode()).digest()
                ):
                    # The same phone can reconnect after Android loses its in-memory ID.
                    recovery_digest = previous_digest
                    self.remove(role, 'phone_rejoined')
                elif existing["native"]:
                    self.trace_stream(existing, 'join_rejected', 'Room.join', 'duplicate_phone')
                    raise SignalError(409, "Another native phone session is active. Disconnect it before pairing this device.")
                else:
                    raise SignalError(409, f"Another {role} page is open. Close it, then wait up to 8 seconds.")
            client_id = secrets.token_urlsafe(24)
            self.clients[role] = {"id": client_id, "seen": self.clock(), "events": [],
                                  "native": native, "recovery_digest": recovery_digest,
                                  "local_viewer": role == "viewer" and local_viewer}
            if role == 'viewer':
                phone = self.clients.get('phone')
                if phone and phone.get('share_id'):
                    self.trace_stream(phone, 'viewer_joined', 'Room.join')
            other = "viewer" if role == "phone" else "phone"
            if other in self.clients:
                self.emit(other, {"type": "peer-ready"})
                self.emit(role, {"type": "peer-ready"})
            return {"clientId": client_id}

    def bind_native_recovery(self, client_id, credential, *, auto_viewer_history=False):
        with self.lock:
            phone = self.clients.get("phone")
            if phone and phone["native"] and phone["id"] == client_id:
                phone["recovery_digest"] = hashlib.sha256(credential.encode()).digest()
                phone["auto_viewer_history"] = auto_viewer_history

    def events(self, client_id):
        with self.lock:
            role, client = self.client(client_id)
            events, client["events"] = client["events"], []
            result = {"events": events}
            if client["native"]:
                sharing = bool(client.get("share_id"))
                if sharing:
                    client["share_seen"] = self.clock()
                result["shareActive"] = sharing
            elif role == "viewer":
                phone = self.clients.get("phone")
                result["publisher"] = ("android" if phone["native"] else "browser") if phone else None
                result["nativeSharing"] = bool(phone and phone.get("share_id"))
                if result["nativeSharing"] and phone.get("frame_transport") == "jpeg":
                    result["frameStream"] = phone["share_id"]
                if client['id'] == self.trace_viewer:
                    result['streamTrace'] = list(self.stream_trace)
            return result

    def send(self, client_id, message, *, confirmed_native=False):
        with self.lock:
            role, client = self.client(client_id)
            if client["native"]:
                if not confirmed_native:
                    raise SignalError(403, "Native signaling requires the paired phone identity.")
                return self.native_signal(client, message)

            allowed = {"phone": {"offer", "candidate", "camera-stopped"},
                       "viewer": {"answer", "candidate", "frame-received", "receiver-stalled"}}
            if not isinstance(message, dict) or message.get("type") not in allowed[role]:
                raise SignalError(400, "Unsupported message for this role.")
            other = "viewer" if role == "phone" else "phone"
            self.emit(other, message)
            phone = self.clients.get('phone')
            if role == 'viewer' and phone and phone.get('trace_peer') and message.get('session') == phone['trace_peer']:
                event = {'answer': 'answer_received', 'frame-received': 'first_video_frame_received',
                         'receiver-stalled': 'viewer_frames_stalled'}.get(message['type'])
                if event:
                    self.trace_stream(phone, event, 'Room.send_viewer')
            return {"ok": True}

    def native_signal(self, phone, message):
        kind = message.get("type") if isinstance(message, dict) else None
        share_id = message.get("shareId") if isinstance(message, dict) else None
        if not isinstance(share_id, str) or not SHARE_ID.fullmatch(share_id):
            raise SignalError(400, "Missing native sharing identifier.")
        if kind == "camera-started":
            transport = message.get("transport", "webrtc")
            if transport not in ("jpeg", "webrtc"):
                raise SignalError(400, "Unsupported camera transport.")
            if phone.get("share_id") == share_id and phone.get("frame_transport") != transport:
                raise SignalError(409, "Stop sharing before changing camera transport.")
            if phone.get("share_id") != share_id:
                self.stop_native_share(phone, 'share_replaced', 'Room.native_signal')
                self.stream_trace.clear()
                self.trace_viewer = None
                phone["share_id"] = share_id
                phone["frame_transport"] = transport
                self.trace_stream(phone, 'signaling_connected', 'Room.native_signal')
            phone["share_seen"] = self.clock()
            result = {"ok": True, "viewerPresent": "viewer" in self.clients}
            if transport == "jpeg":
                result["transport"] = "jpeg"
            return result
        if phone.get("share_id") != share_id:
            raise SignalError(409, "Native video sharing is off or has changed.")
        if kind == "camera-stopped":
            self.stop_native_share(phone, 'phone_camera_stopped', 'Room.native_signal')
            return {"ok": True}
        if phone.get("frame_transport") == "jpeg":
            raise SignalError(409, "This share uses the JPEG relay.")
        session = message.get("session")
        if not isinstance(session, str) or not SHARE_ID.fullmatch(session):
            raise SignalError(400, "Missing native negotiation identifier.")
        if kind == "offer":
            description = message.get("description")
            sdp = description.get("sdp") if isinstance(description, dict) else None
            if (not isinstance(sdp, str) or description.get("type") != "offer"
                    or len(sdp) > 24000 or re.findall(r"(?m)^m=([^\s]+)", sdp) != ["video"]):
                raise SignalError(400, "Native sharing accepts a video-only offer.")
        elif kind == "candidate":
            candidate = message.get("candidate")
            if (not isinstance(candidate, dict) or not isinstance(candidate.get("candidate"), str)
                    or len(candidate["candidate"]) > 2048 or candidate.get("sdpMLineIndex") != 0):
                raise SignalError(400, "Invalid native ICE candidate.")
        else:
            raise SignalError(400, "Unsupported native sharing message.")
        self.emit("viewer", {key: value for key, value in message.items() if key != "shareId"})
        if kind == 'offer' and DIAGNOSTIC_UUID.fullmatch(session):
            phone['trace_peer'] = session
            self.trace_stream(phone, 'offer_sent', 'Room.native_signal')
        return {"ok": True}

    def leave(self, client_id):
        with self.lock:
            role, _ = self.client(client_id)
            self.remove(role)
            return {"ok": True}

    def frame_phone(self, client_id, share):
        role, phone = self.client(client_id)
        if role != "phone" or not phone["native"]:
            raise SignalError(403, "Native camera publisher required.")
        if phone.get("frame_transport") != "jpeg" or phone.get("share_id") != share:
            raise SignalError(409, "Camera sharing is off or has changed.")
        return phone

    def save_frame(self, client_id, share, sequence, timestamp, jpeg):
        with self.lock:
            phone = self.frame_phone(client_id, share)
            if "viewer" not in self.clients:
                return {"viewerPresent": False}
            previous_sequence = phone.get("frame_sequence", 0)
            now = self.clock()
            if sequence <= previous_sequence:
                raise SignalError(409, "Stale camera frame.")
            if previous_sequence and now - phone["frame_seen"] < 0.09:
                raise SignalError(429, "Camera frame rate exceeded.")
            phone["frame_sequence"], phone["frame_seen"] = sequence, now
            phone["latest_frame"] = {"sequence": sequence, "timestamp": timestamp, "jpeg": jpeg, "seen": now}
            if not previous_sequence:
                self.trace_stream(phone, "first_video_frame_received", "Room.save_frame")
            if self.on_native_frame is not None:
                try:
                    received = memory_now()
                    captured = datetime.fromtimestamp(timestamp / 1000, timezone.utc).replace(tzinfo=None)
                    self.on_native_frame(client_id, share, jpeg, received, captured)
                except Exception:
                    # Archiving must never prevent the viewer receiving accepted frames.
                    LOGGER.exception("Oraya stream memory could not accept a frame.")
            return {"viewerPresent": True, "accepted": True}

    def discard_idle_frame(self):
        with self.lock:
            phone = self.clients.get("phone")
            frame = phone and phone.get("latest_frame")
            if frame and self.clock() - frame["seen"] > JPEG_FRAME_TTL:
                phone.pop("latest_frame", None)

    def viewer_frame(self, client_id, share, after):
        with self.lock:
            role, _ = self.client(client_id)
            if role != "viewer":
                raise SignalError(403, "Paired viewer required.")
            phone = self.clients.get("phone")
            if not phone or phone.get("frame_transport") != "jpeg" or phone.get("share_id") != share:
                raise SignalError(409, "Camera sharing is off or has changed.")
            frame = phone.get("latest_frame")
            if not frame or frame["sequence"] <= after:
                return None
            age = self.clock() - frame["seen"]
            if age > JPEG_FRAME_TTL:
                return None
            return frame, int(age * 1000)

    def authorize_phone(self, client_id):
        with self.lock:
            try:
                role, client = self.client(client_id)
            except SignalError as error:
                raise PhoneSessionError(error.status, error.message) from None
            if role != "phone":
                raise PhoneSessionError(403, "Only the active phone can request text reading.")
            return client["native"]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # Pairing links, SDP, and ICE addresses are never written to logs.

    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def respond(self, status, body, content_type="application/json; charset=utf-8", extra_headers=None):
        if isinstance(body, dict):
            path = urlsplit(self.path).path
            if path in ("/api/read-text", "/api/visual-answer", "/api/automatic/read-text"):
                supplied = self.headers.get("X-Oraya-Request", "")
                body = {**body, "request_id": supplied if re.fullmatch(r"[a-f0-9-]{36}", supplied) else secrets.token_hex(16)}
            if path in VISUAL_TRACE_PATHS and self.server.visual_diagnostics:
                error = body.get("error")
                outcome = error.get("code") if isinstance(error, dict) else None
                if not outcome:
                    outcome = "provider_refusal" if body.get("provider_outcome") == "refusal" else body.get("status", "request_rejected")
                if not isinstance(outcome, str) or not re.fullmatch(r"[a-z_]{1,40}", outcome):
                    outcome = "unknown"
                trace = getattr(self, "visual_trace", {})
                request_id = body.get("request_id", "")
                if not isinstance(request_id, str) or not DIAGNOSTIC_UUID.fullmatch(request_id):request_id = secrets.token_hex(16)
                observation = trace.get("observation", "")
                if not isinstance(observation, str) or not DIAGNOSTIC_UUID.fullmatch(observation):observation = "none"
                validation = trace.get("validation", "not_checked")
                gemini = "not_called"
                if trace.get("image") == "received" and outcome in ("invalid_image", "image_format", "dimensions"):
                    validation = "rejected"
                if trace.get("provider") == "Gemini" and trace.get("inference") == "started" and not outcome.startswith("local_"):
                    gemini = outcome
                persistence = trace.get("persistence", "not_requested")
                if path in ('/api/memory/save', '/api/memory/visual') and persistence != "not_requested":
                    persistence = "already_saved" if body.get("retry") else outcome
                LOGGER.warning("Oraya visual response HTTP %d outcome=%s endpoint=%s request_id=%s observation=%s "
                               "session=%s hosted=%s image=%s validation=%s ocr=%s question_policy=%s language=%s request_shape=%s visual_intent=%s gemini=%s persistence=%s",
                               status, outcome, path, request_id, observation, trace.get("session", "not_checked"),
                               trace.get("hosted", "not_checked"), trace.get("image", "not_read"), validation,
                               trace.get("ocr", "not_called"), trace.get("question_policy", "not_checked"),
                               trace.get("language", "not_checked"), trace.get("request_shape", "not_checked"),
                               trace.get("visual_intent", "not_checked"), gemini, persistence)
            elif path in VISUAL_PROVIDER_PATHS and self.server.visual_diagnostics:
                error = body.get("error")
                code = error.get("code") if isinstance(error, dict) else None
                outcome = code if code in ('phone_session', 'consent', 'provider_consent', 'configuration_missing', 'session_limit') else ('ok' if status == 200 else 'request_rejected')
                provider = body.get("provider")
                flags = {True: "true", False: "false"}
                LOGGER.warning("Oraya provider status HTTP %d outcome=%s endpoint=%s session=%s provider=%s configured=%s consent=%s",
                               status, outcome, path, getattr(self, "visual_trace", {}).get("session", "not_checked"),
                               provider if provider in ('Gemini', 'OpenAI') else 'unknown',
                               flags.get(body.get("configured"), "unknown"), flags.get(body.get("consent"), "unknown"))
            body = json.dumps(body).encode("utf-8")
        self.send_response(status)
        phone_page = urlsplit(self.path).path == "/phone"
        script_policy = "script-src 'self' 'wasm-unsafe-eval'; " if phone_page else "script-src 'self'; "
        for key, value in {
            "Content-Type": content_type, "Content-Length": str(len(body)),
            "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff", "Permissions-Policy": "camera=(self), microphone=(self)" if urlsplit(self.path).path == "/phone" else "camera=(self), microphone=()",
            "Content-Security-Policy": "default-src 'self'; " + script_policy + "style-src 'self'; connect-src 'self'; media-src 'self' blob:; img-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'",
        }.items():
            self.send_header(key, value)
        for key, value in (extra_headers or {}).items(): self.send_header(key, value)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, ssl.SSLError):
            pass  # Stop/navigation can intentionally abandon a snapshot response.

    def check_request(self, post=False):
        if not ipaddress.ip_address(self.client_address[0]).is_private:
            raise SignalError(403, "Local-network clients only.")
        host = self.headers.get("Host", "")
        if host not in self.server.allowed_hosts:
            raise SignalError(421, "Use the configured Oraya server URL.")
        if getattr(self.server, "proxy_mode", False) is True and urlsplit(self.path).path != "/health" and self.headers.get("X-Forwarded-Proto", "").lower() != "https":
            raise SignalError(400, "Connect through the HTTPS endpoint.")
        if post:
            origin = self.headers.get("Origin")
            # Native clients do not send a browser Origin header. They must opt
            # into this path explicitly and still present the unguessable room
            # bearer token in authenticate(); a foreign browser Origin remains
            # rejected even if it copies this marker.
            native = Handler.is_native(self)
            if origin != f"https://{host}" and not native:
                raise SignalError(403, "Same-origin request required.")

    def is_native(self):
        return not self.headers.get("Origin") and self.headers.get("X-Oraya-Native") == "react-native"

    def authenticate(self):
        token = self.headers.get("Authorization", "")
        if not hmac.compare_digest(token, "Bearer " + self.server.room_token):
            raise SignalError(403, "Use the complete pairing link printed by the server.")

    def do_GET(self):
        try:
            self.check_request()
            url = urlsplit(self.path)
            if url.path == '/pair':
                if getattr(self.server, "proxy_mode", False) is True:
                    raise SignalError(404, "Pair from the administrator's private deployment configuration.")
                if not ipaddress.ip_address(self.client_address[0]).is_loopback:
                    raise SignalError(403, 'Pairing links are available only on the laptop itself.')
                phone=f'https://{self.server.phone_ip}:{self.server.server_port}/phone?room={quote(self.server.room_token)}&simple=1'
                viewer=f'https://localhost:{self.server.server_port}/viewer?room={quote(self.server.room_token)}'
                page='<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Oraya setup links</title><link rel="stylesheet" href="/style.css"><main><h1>Oraya: connect your phone</h1><p>Keep this page private. Both devices must use the same Wi-Fi and trust the existing Oraya certificate.</p><h2>1. Phone</h2><p>Open this complete link in Chrome on Android/Samsung or Safari on iPhone. It opens the simpler controls.</p><p class="pair-url"><a id="phone-link" href="{phone}">{phone}</a></p><h2>2. Laptop viewer</h2><p><a id="viewer-link" href="{viewer}">Open laptop viewer</a></p><p class="pair-url">{viewer}</p><p>On the phone, tap Start camera, allow camera access, then Read text. Never use a link ending with an empty room=.</p><p>If the browser shows a certificate warning, install and trust the existing public CA manually; do not bypass the warning.</p></main></html>'.format(phone=escape(phone,quote=True),viewer=escape(viewer,quote=True))
                self.respond(200,page.encode('utf-8'),'text/html; charset=utf-8')
            elif url.path == '/manifest.webmanifest':
                supplied=parse_qs(url.query).get('room',[''])[0]
                if not hmac.compare_digest(supplied,self.server.room_token):raise SignalError(403,'Use the paired phone link to prepare an installable shortcut.')
                manifest={"id":"/phone?simple=1","name":"Oraya assistive camera","short_name":"Oraya","description":"Oraya camera reading and accessibility controls","start_url":"/phone?room="+quote(supplied,safe='')+"&simple=1","scope":"/","display":"standalone","orientation":"any","background_color":"#101916","theme_color":"#101916","icons":[{"src":"/icons/oraya-192.png","sizes":"192x192","type":"image/png","purpose":"any"},{"src":"/icons/oraya-512.png","sizes":"512x512","type":"image/png","purpose":"any maskable"}]}
                self.respond(200,json.dumps(manifest,separators=(',',':')).encode('utf-8'),'application/manifest+json; charset=utf-8')
            elif url.path in STATIC:
                path = ROOT / STATIC[url.path]
                kind = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                        ".mjs": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
                        ".png": "image/png", ".wasm": "application/wasm", ".tflite": "application/octet-stream",
                        ".txt": "text/plain; charset=utf-8"}[path.suffix]
                if not path.is_file():
                    raise SignalError(404, "Static files are unavailable.")
                self.respond(200, path.read_bytes(), kind)
            elif url.path == "/api/camera/frame":
                self.authenticate()
                query = parse_qs(url.query)
                client = query.get("client", [""])[0]
                share = query.get("share", [""])[0]
                after = query.get("after", ["0"])[0]
                if not DIAGNOSTIC_UUID.fullmatch(share) or not re.fullmatch(r"[0-9]{1,10}", after):
                    raise SignalError(400, "Invalid camera frame request.")
                with self.server.room.lock:
                    role, _ = self.server.room.client(client)
                    if role != "viewer":
                        raise SignalError(403, "Paired viewer required.")
                if not self.server.room.frame_download.acquire(blocking=False):
                    raise SignalError(429, "Viewer frame request already in flight.")
                try:
                    latest = self.server.room.viewer_frame(client, share, int(after))
                    if latest is None:
                        self.respond(204, b"", "image/jpeg")
                    else:
                        frame, age = latest
                        self.respond(200, frame["jpeg"], "image/jpeg", extra_headers={
                            "X-Oraya-Frame-Sequence": str(frame["sequence"]),
                            "X-Oraya-Frame-Time": str(frame["timestamp"]),
                            "X-Oraya-Frame-Age-Ms": str(age),
                        })
                finally:
                    self.server.room.frame_download.release()
            elif url.path == "/api/events":
                self.authenticate()
                client=parse_qs(url.query).get("client", [""])[0]
                result=self.server.room.events(client)
                result['dashboard']=self.server.dashboard.snapshot(client)
                with self.server.room.lock:
                    phone=self.server.room.clients.get('phone')
                    native_phone_id=phone['id'] if phone and phone['native'] else None
                if native_phone_id:
                    archive=self.server.stream_memory.status(native_phone_id)
                    result['dashboard']['archive']={key:archive[key] for key in ('enabled','state','received','saved','skipped')}
                self.respond(200,result)
            elif url.path == "/health":
                self.respond(200, {"status": "ok", "video_transport": "WebRTC; no public STUN/TURN", "native_frame_protocol": 1, "read_text_protocol": 1, "native_voice_fallback": 1, "native_voice_history": 1, "native_history_ocr_readback": 1, "native_stream_memory": 1, "native_question_frame": 1, "rolling_native_memory": 1, "ranked_native_window": 1, "native_history_photos": 1, "native_auto_viewer_history": 1})
            else:
                self.respond(404, {"error": "Not found. Use /phone or /viewer with the printed room link."})
        except SignalError as error:
            self.respond(error.status, {"error": error.message})

    def do_POST(self):
        self.visual_trace = {}
        try:
            self.check_request(post=True)
            self.authenticate()
            if urlsplit(self.path).path == "/api/camera/frame":
                self.receive_camera_frame()
                return
            if urlsplit(self.path).path == "/api/visual-answer":
                self.visual_answer()
                return
            if urlsplit(self.path).path == "/api/automatic/read-text":
                self.read_text(automatic=True)
                return
            if urlsplit(self.path).path == "/api/read-text":
                self.read_text()
                return
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 65536:
                raise SignalError(413, "Signaling request too large or empty.")
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise SignalError(400, "Expected a JSON object.")
            path = urlsplit(self.path).path
            if path.startswith('/api/history-answer/'):
                self.history_answer_command(path,data)
                return
            if path.startswith('/api/semantic/'):
                self.semantic_command(path,data)
                return
            if path.startswith('/api/dashboard/'):
                self.dashboard_command(path,data)
                return
            if path.startswith('/api/stream-memory/'):
                self.stream_memory_command(path,data)
                return
            if path == '/api/automatic/control':
                client=self.headers.get('X-Oraya-Client','');self.server.room.authorize_phone(client)
                try:
                    if set(data)!={'enabled','run_id'}:raise LiveOCRError(400,'auto_control','Invalid automatic capture control.')
                    self.respond(200,self.server.automatic.control(client,data['enabled'],data['run_id'],cancel=lambda observation:self.server.memory.cancel(client,observation) if client in self.server.memory.states else None))
                except LiveOCRError as error:self.respond(error.status,{'error':{'code':error.code,'message':error.message}})
                return
            if path in VISUAL_PROVIDER_PATHS:
                client=self.headers.get('X-Oraya-Client','')
                self.visual_trace['session'] = 'denied'
                self.server.room.authorize_phone(client)
                self.visual_trace['session'] = 'authorized'
                try:
                    if path=='/api/visual-config' and not data:result=self.server.hosted.describe(client)
                    elif path=='/api/visual-consent' and set(data) in ({'enabled'},{'enabled','provider'}):result=self.server.hosted.control(client,data['enabled'],data.get('provider'))
                    else:raise VisualError(400,'consent','Invalid hosted consent request.')
                    self.respond(200,result)
                except VisualError as error:self.respond(error.status,{'error':{'code':error.code,'message':error.message}})
                return
            if path.startswith("/api/memory/"):
                self.memory_command(path, data)
                return
            if path == "/api/join":
                native = self.is_native()
                address=ipaddress.ip_address(self.client_address[0])
                local_viewer=not self.server.proxy_mode and (address.is_loopback or str(address)==self.server.phone_ip)
                result = self.server.room.join(data.get("role"), native=native, local_viewer=local_viewer,
                                               recovery_cookie=self.memory_cookie() if native else None)
            elif path == "/api/signal":
                client = data.get("clientId")
                confirmed = self.is_native() and self.headers.get("X-Oraya-Client") == client
                result = self.server.room.send(client, data.get("message"), confirmed_native=confirmed)
            elif path == "/api/leave":
                result = self.server.room.leave(data.get("clientId"))
            else:
                raise SignalError(404, "Unknown signaling endpoint.")
            self.respond(200, result)
        except PhoneSessionError as error:
            body = {"code": "phone_session", "message": error.message} if self.is_native() else error.message
            self.respond(error.status, {"error": body})
        except SignalError as error:
            self.respond(error.status, {"error": error.message})
        except (ValueError, TypeError):
            self.respond(400, {"error": "Invalid JSON request."})

    def stream_memory_command(self,path,data):
        client=self.headers.get('X-Oraya-Client','')
        try:
            if not self.is_native() or not self.server.room.authorize_phone(client):
                raise MemoryFailure('stream_memory_session','Live capture saving requires a native phone.',403)
            if path=='/api/stream-memory/status' and not data:
                result=self.server.stream_memory.status(client)
            elif path=='/api/stream-memory/control' and set(data)=={'enabled'}:
                result=self.server.stream_memory.control(client,data['enabled'],self.memory_cookie())
            else:
                raise MemoryFailure('stream_memory_input','Invalid live capture saving request.',400)
            self.respond(200,result)
        except MemoryFailure as error:
            self.respond(error.status,{'error':{'code':error.code,'message':error.message}})

    def history_answer_command(self,path,data):
        client=self.headers.get('X-Oraya-Client','')
        try:
            self.server.room.authorize_phone(client);service=self.server.history_answers
            if path=='/api/history-answer/config' and not data:
                result=service.access.describe(client)
                photos=service.photos.describe(client)
                result.update(photos_available=self.is_native() and photos['configured'],
                              photos_consent=self.is_native() and photos['consent'],photos_generation=photos['generation'])
            elif path=='/api/history-answer/photos' and set(data)=={'enabled','provider'}:
                if not self.is_native() or not self.server.room.authorize_phone(client):
                    raise VisualError(403,'history_request','Saved photo permission requires the native phone.')
                if data['enabled'] is True:
                    self.server.memory.check_credential(client,self.memory_cookie())
                    if not service.access.describe(client)['consent']:
                        raise VisualError(403,'consent_required','Enable Gemini answers from saved memories first.')
                result=service.photos.control(client,data['enabled'],data['provider'])
                if not data['enabled']:service.cancel(client)
            elif path=='/api/history-answer/consent' and set(data)=={'enabled','provider'}:
                if data['enabled']:self.server.memory.available();self.server.memory.check_credential(client,self.memory_cookie())
                result=service.access.control(client,data['enabled'],data['provider'])
                if not data['enabled']:
                    service.cancel(client);service.photos.revoke(client)
                    self.server.dashboard.revoke_history_answers(client)
            elif path=='/api/history-answer/cancel' and set(data)=={'request_id'}:
                result=service.cancel(client,data['request_id'])
            else:
                self.server.memory.check_credential(client,self.memory_cookie())
                if path=='/api/history-answer/validate' and set(data)=={'evidence','start','end'}:
                    service.validate(client,**{'selection':data['evidence'],'start':data['start'],'end':data['end']});result={'status':'valid'}
                elif path=='/api/history-answer/voice':
                    if not self.is_native() or not self.server.room.authorize_phone(client):
                        raise VisualError(403,'history_request','Spoken history answers require a native phone.')
                    grant=self.server.dashboard.activity_grant(client)
                    selected=service.select_for_voice(client,data,self.server.semantic.search)
                    if selected['evidence']:
                        with self.server.inference_priority.manual_job(time.monotonic()+30):result=service.execute(client,selected,voice=True)
                        if result.get('photo_notes_saved'):
                            self.server.dashboard.history_changed(client)
                            self.server.semantic.notify_saved(client)
                        if result.get('provider_outcome')=='local_ocr_readback':
                            LOGGER.warning('Oraya saved-memory voice used local OCR after %s',result['hosted_error_code'])
                    else:
                        result={'status':'insufficient_evidence','answer':'','references':[],
                                'request_id':data['request_id'],'response_language':data['language']}
                    if selected['evidence'] or self.headers.get('X-Oraya-History-If-Match')!='1':
                        self.server.dashboard.record_question_answer(client,result,data['question'],grant,kind='history_generated')
                elif path=='/api/history-answer/answer':
                    grant=self.server.dashboard.activity_grant(client)
                    with self.server.inference_priority.manual_job(time.monotonic()+30):result=service.execute(client,data)
                    self.server.dashboard.record_history(client,result,data['question'])
                    self.server.dashboard.record_question_answer(client,result,data['question'],grant,kind='history_generated')
                else:raise VisualError(400,'history_request','Invalid historical answer operation.')
            self.respond(200,result)
        except (VisualError,MemoryFailure,LiveOCRError,SemanticError) as exc:
            if path=='/api/history-answer/voice':
                LOGGER.warning('Oraya saved-memory voice failed HTTP %d code=%s',exc.status,exc.code)
            self.respond(exc.status,{**getattr(exc,'details',{}),'error':{'code':exc.code,'message':exc.message}})
        except SignalError as exc:
            if path=='/api/history-answer/voice':LOGGER.warning('Oraya saved-memory voice failed HTTP %d code=phone_session',exc.status)
            self.respond(exc.status,{'error':{'code':'phone_session','message':exc.message}})
        except Exception as exc:
            if path=='/api/history-answer/voice':LOGGER.error('Oraya saved-memory voice failed unexpectedly (%s)',type(exc).__name__)
            self.respond(503,{'error':{'code':'history_unavailable','message':'Historical answering is unavailable. Local OCR and recall remain available.'}})

    def semantic_command(self,path,data):
        client=self.headers.get('X-Oraya-Client','')
        try:
            self.server.room.authorize_phone(client)
            if path=='/api/semantic/status' and not data:
                if self.server.memory.store is not None:self.server.memory.check_credential(client,self.memory_cookie())
                result=self.server.semantic.describe(client)
            else:
                self.server.memory.available();self.server.memory.check_credential(client,self.memory_cookie())
                if path=='/api/semantic/index' and set(data)=={'retry'} and type(data['retry']) is bool:result=self.server.semantic.index(client,data['retry'])
                elif path=='/api/semantic/search' and set(data)=={'query','start','end','anchor','cursor'}:result=self.server.semantic.search(client,**data)
                else:raise SemanticError('semantic_request','Invalid semantic request.',400)
            payload=json.dumps(result,ensure_ascii=False,allow_nan=False).encode('utf-8')
            if len(payload)>200*1024:raise SemanticError('semantic_limit','Semantic response exceeds its bound. Narrow the time filters.',413)
            self.respond(200,payload)
        except (SemanticError,MemoryFailure) as exc:self.respond(exc.status,{'error':{'code':exc.code,'message':exc.message}})
        except SignalError as exc:self.respond(exc.status,{'error':{'code':'phone_session','message':exc.message}})
        except Exception:self.respond(503,{'error':{'code':'semantic_unavailable','message':'Semantic search is unavailable. Literal search remains available.'}})

    def dashboard_command(self,path,data):
        client=self.headers.get('X-Oraya-Client','')
        try:
            dashboard=self.server.dashboard
            if path=='/api/dashboard/control':result=dashboard.control(client,data,self.memory_cookie())
            elif path=='/api/dashboard/publish':result=dashboard.publish(client,data)
            elif path=='/api/dashboard/release' and set(data)=={'viewer_reference'}:result=dashboard.release(client,data['viewer_reference'])
            elif path=='/api/dashboard/history':result=dashboard.history_page(client,data)
            elif path=='/api/dashboard/semantic':result=dashboard.semantic_page(client,data,self.server.semantic)
            elif path=='/api/dashboard/image':
                image,mime=dashboard.image(client,data);self.respond(200,image,mime);return
            elif path=='/api/dashboard/question-image':
                image,mime=dashboard.question_image(client,data);self.respond(200,image,mime);return
            else:raise DashboardError(400,'dashboard_input','Unknown dashboard request.')
            payload=json.dumps(result,ensure_ascii=False,allow_nan=False).encode('utf-8')
            if len(payload)>200*1024:raise DashboardError(413,'dashboard_limit','Dashboard response exceeds its bound. Narrow the history filter.')
            self.respond(200,payload)
        except (DashboardError,MemoryFailure,SemanticError) as exc:
            if isinstance(exc,MemoryFailure) and exc.code not in ('filter','invalid_time','expired','deleted','history_changed','scope','credential'):
                with self.server.dashboard.lock:
                    if data.get('revision')==self.server.dashboard.revision and self.server.dashboard.pair and client==self.server.dashboard.pair[1]:self.server.dashboard.history_error=True
            self.respond(exc.status,{'error':{'code':exc.code,'message':exc.message}})
        except SignalError as exc:self.respond(exc.status,{'error':{'code':'dashboard_session','message':exc.message}})
        except Exception:self.respond(503,{'error':{'code':'dashboard_unavailable','message':'Dashboard history is unavailable. OCR and camera controls remain separate.'}})

    def receive_camera_frame(self):
        if not self.is_native():
            raise SignalError(403, "Native camera publisher required.")
        client = self.headers.get("X-Oraya-Client", "")
        share = self.headers.get("X-Oraya-Share", "")
        if not DIAGNOSTIC_UUID.fullmatch(share):
            raise SignalError(400, "Invalid camera share.")
        room = self.server.room
        with room.lock:
            room.frame_phone(client, share)
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 < length <= JPEG_MAX_REQUEST:
            raise SignalError(413, "Camera frame exceeds its size limit.")
        if not room.frame_upload.acquire(blocking=False):
            raise SignalError(429, "Camera upload already in flight.")
        try:
            try:
                data = json.loads(self.rfile.read(length))
            except TimeoutError as error:
                raise SignalError(408, "Camera frame upload timed out.") from error
            if not isinstance(data, dict) or data.keys() != {"sequence", "timestamp", "jpeg"}:
                raise SignalError(400, "Invalid camera frame fields.")
            sequence, timestamp = data["sequence"], data["timestamp"]
            if (type(sequence) is not int or not 0 < sequence < 10**10
                    or type(timestamp) is not int or not 0 < timestamp < 10**14
                    or not isinstance(data["jpeg"], str)):
                raise SignalError(400, "Invalid camera frame metadata.")
            try:
                jpeg = base64.b64decode(data["jpeg"], validate=True)
                if not 0 < len(jpeg) <= JPEG_MAX_BYTES:
                    raise SignalError(413, "Camera JPEG exceeds its size limit.")
                if not jpeg.endswith(b"\xff\xd9"):
                    raise ValueError("Missing JPEG terminator")
                with Image.open(BytesIO(jpeg)) as image:
                    if (image.format != "JPEG" or max(image.size) > 640
                            or image.width * image.height > 640 * 480):
                        raise ValueError("Invalid camera resolution or format")
                    image.load()
            except (binascii.Error, OSError, ValueError, Image.DecompressionBombError) as error:
                raise SignalError(400, "Invalid camera JPEG.") from error
            self.respond(200, room.save_frame(client, share, sequence, timestamp, jpeg))
        finally:
            room.frame_upload.release()

    def memory_cookie(self):
        raw=self.headers.get('Cookie','')
        if len(raw)>4096:return None
        cookie=SimpleCookie()
        try:cookie.load(raw)
        except CookieError:return None
        return cookie[COOKIE_NAME].value if COOKIE_NAME in cookie else None

    def memory_command(self, path, data):
        client = self.headers.get("X-Oraya-Client", "")
        if path in ('/api/memory/save', '/api/memory/visual'):
            self.visual_trace.update(session="denied", observation=data.get("observation"))
        self.server.room.authorize_phone(client)
        self.visual_trace["session"] = "authorized"
        try:
            if path == '/api/memory/recover':
                if data:raise MemoryFailure('invalid','Invalid recovery request.',400)
                self.server.history_answers.revoke(client)
                self.server.stream_memory.revoke(client)
                result,credential,age=self.server.memory.recover(client,self.memory_cookie())
                auto_viewer_history=self.is_native() and self.headers.get_all('X-Oraya-Auto-Viewer-History',[])==['1']
                with self.server.room.lock:
                    self.server.room.bind_native_recovery(client,credential,auto_viewer_history=auto_viewer_history)
                    self.server.dashboard.release(client,reset_auto=auto_viewer_history)
                    self.server.dashboard.history_changed(client,True)
                cookie=f'{COOKIE_NAME}={credential}; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age={age}'
                self.respond(200,result,extra_headers={'Set-Cookie':cookie})
                return
            commands = {
                "/api/memory/control": ({"enabled"}, lambda: self.server.memory.control(client, data["enabled"])),
                "/api/memory/save": ({"observation", "generation"}, lambda: self.server.memory.save(client, data["observation"], data["generation"])),
                "/api/memory/visual": ({"observation", "generation", "scene_description", "visual_objects"}, lambda: self.server.memory.save_visual(client, data["observation"], data["generation"], data["scene_description"], data["visual_objects"], self.visual_model())),
                "/api/memory/cancel": ({"observation"}, lambda: self.server.memory.cancel(client, data["observation"])),
                "/api/memory/history": ({"keyword", "start", "end"}, lambda: self.server.memory.history(client, **data)),
                "/api/memory/retrieve": ({"mode", "keyword", "start", "end", "anchor", "cursor"}, lambda: self.server.memory.retrieve(client, **data)),
                "/api/memory/observation": ({"observation"}, lambda: self.server.memory.observation(client, data["observation"])),
                "/api/memory/clear": (set(), lambda: self.server.memory.clear(client)),
            }
            if path not in commands or set(data) != commands[path][0]:
                raise MemoryFailure("invalid", "Invalid session-memory request.", 400)
            if path in ('/api/memory/save', '/api/memory/visual'):self.visual_trace["persistence"] = "requested"
            self.server.memory.available()
            self.server.memory.check_credential(client,self.memory_cookie())
            if path=='/api/memory/clear' or (path=='/api/memory/control' and data['enabled'] is False):
                self.server.stream_memory.revoke(client)
            if path=='/api/memory/clear':
                self.server.history_answers.cancel(client)
                self.server.dashboard.history_changed(client,True)
            result=commands[path][1]()
            if path in ('/api/memory/save','/api/memory/visual') and not result.get('retry',False):
                self.server.dashboard.history_changed(client)
                try:self.server.semantic.notify_saved(client)
                except Exception:pass  # Derived indexing never changes a committed save acknowledgement.
            self.respond(200,result)
        except MemoryFailure as error:
            if error.code not in ('cancelled','expired','credential') and path=='/api/memory/save' and self.server.automatic.is_automatic(client,data.get('observation')):
                self.server.automatic.storage_failure(client,data.get('observation'),data.get('generation'),self.server.memory.states[client].scope.session if client in self.server.memory.states else None)
            self.respond(error.status, {"error": {"code": error.code, "message": error.message}})
        except Exception:
            if path=='/api/memory/save' and self.server.automatic.is_automatic(client,data.get('observation')):
                self.server.automatic.storage_failure(client,data.get('observation'),data.get('generation'),self.server.memory.states[client].scope.session if client in self.server.memory.states else None)
            self.respond(503, {"error": {"code": "database_unavailable", "message": "Session memory failed. OCR remains available; check MySQL locally."}})

    def visual_model(self):
        provenance=getattr(getattr(self.server,'visual',None),'provider',None)
        provenance=getattr(provenance,'provenance',{})
        provider=provenance.get('provider','unknown');model=provenance.get('model') or 'unknown'
        value=f'{provider}/{model}'
        return value[:100]

    def visual_answer(self):
        client=self.headers.get('X-Oraya-Client','');permit=None
        trace = self.visual_trace
        trace["session"] = "denied"
        try:
            native_phone = self.server.room.authorize_phone(client)
            trace["session"] = "authorized"
            hosted = self.server.hosted
            grant = self.server.dashboard.activity_grant(client)
            memory_context=None
            if hosted.settings.enabled:
                # The stable APK opts in explicitly but does not send a generation header.
                trace["hosted"] = "denied"
                permit = hosted.permit(client, self.headers.get('X-Oraya-Hosted-Generation'),
                                       use_session_generation=native_phone and self.is_native() and hosted.settings.provider == 'Gemini')
                trace.update(hosted="allowed", provider=getattr(hosted.settings, 'provider', 'OpenAI'))
                if native_phone and self.is_native() and trace['provider']=='Gemini':
                    try:memory_context=self.server.memory.visual_context(client,self.memory_cookie())
                    except MemoryFailure:pass  # Valid answering remains available without memory authorization.
            fallback_headers = self.headers.get_all('X-Oraya-Voice-Fallback', [])
            voice_fallback = bool(fallback_headers)
            intent_headers = self.headers.get_all('X-Oraya-Visual-Intent', [])
            if voice_fallback and (fallback_headers != ['1'] or intent_headers
                                   or len(self.headers.get_all('X-Oraya-Question', [])) != 1):
                raise VisualError(400, 'voice_fallback', 'Send one voice question without a predefined visual intent.')
            if voice_fallback and not (native_phone and self.is_native() and permit
                                       and hosted.settings.provider == 'Gemini'):
                raise VisualError(403, 'voice_fallback', 'Voice questions require a native phone with Gemini consent.')
            deadline=time.monotonic()+REQUEST_SECONDS-VISUAL_RESPONSE_HEADROOM
            mime,read=camera_upload(self,deadline)
            with self.server.inference_priority.manual_job(deadline,lambda:self.server.automatic.interrupt(client)):
                image=read();request_id=self.headers.get('X-Oraya-Request','');ocr_evidence=None
                trace.update(image="received", observation=request_id)
                response_language=self.headers.get("X-Oraya-Language","en")
                if intent_headers:
                    trace["visual_intent"] = "rejected"
                    prompts = VISUAL_INTENT_PROMPTS.get(intent_headers[0]) if len(intent_headers) == 1 else None
                    if not (native_phone and self.is_native()) or prompts is None:
                        raise VisualError(400, 'visual_intent', 'Use a supported native visual intent.')
                    if len(self.headers.get_all('X-Oraya-Question', [])) != 1 or len(self.headers.get_all('X-Oraya-Language', [])) > 1:
                        raise VisualError(400, 'visual_intent_conflict', 'Use one canonical question and language for the visual intent.')
                encoded_question=self.headers.get('X-Oraya-Question','')
                if len(encoded_question)>6000:raise VisualError(400,'question','Review a question of 1–500 characters.')
                try:question=unquote(encoded_question,encoding='utf-8',errors='strict')
                except UnicodeError:raise VisualError(400,'question','Question encoding is invalid.') from None
                if intent_headers:
                    canonical = prompts.get(response_language)
                    if canonical is None or question != canonical:
                        raise VisualError(400, 'visual_intent_conflict', 'Use the canonical question and language for the visual intent.')
                    question = canonical
                    trace["visual_intent"] = intent_headers[0]
                else:
                    trace["visual_intent"] = "voice_fallback" if voice_fallback else "legacy"
                # Same-capture OCR is optional. Reserve the configured hosted inference window.
                ocr_deadline = deadline - hosted.settings.timeout if permit is not None else deadline
                if permit is not None and time.monotonic() < ocr_deadline:
                    try:
                        local_ocr=self.server.ocr.execute(lambda:image,mime,ocr_deadline)
                        trace["ocr"] = "completed"
                        raw_text=local_ocr.get('raw_text','')
                        if isinstance(raw_text,str) and len(raw_text.encode('utf-8'))<=16384:
                            ocr_evidence={'request_id':request_id,'image_sha256':hashlib.sha256(image).hexdigest(),'raw_text':raw_text}
                    except LiveOCRError as error:
                        # Current-image questions remain available if local OCR is unavailable.
                        trace["ocr"] = "timeout" if error.code == 'timeout' else "unavailable"
                result=self.server.visual.execute(lambda:image,mime,question,request_id,self.headers.get('X-Oraya-Captured-At',''),deadline,ocr_evidence=ocr_evidence,authorize_send=permit,response_language=response_language,progress=trace.__setitem__ if self.server.visual_diagnostics else None,voice_fallback=voice_fallback)
            self.server.room.authorize_phone(client)
            if permit:permit.check()
            self.server.memory.remember_visual(memory_context,result,self.visual_model())
            self.server.dashboard.record_visual(client,result,question)
            share_frame = voice_fallback and self.headers.get_all('X-Oraya-Dashboard-Question-Frame', []) == ['1']
            self.server.dashboard.record_question_answer(client,result,question,grant,kind="visual",frame=image if share_frame else None)
            self.respond(200,result)
        except SignalError as error:
            trace["session"] = "denied"
            self.respond(error.status,{'status':'processing_error','error':{'code':'phone_session','message':error.message}})
        except (VisualError,LiveOCRError) as error:
            if error.code in ('consent_required', 'consent_revoked'):trace["hosted"] = "denied"
            self.respond(error.status,{**getattr(error,'details',{}),'status':'provider_unavailable' if error.code=='configuration_missing' else 'processing_error','error':{'code':error.code,'message':error.message}})
        except TimeoutError:self.respond(408,{'status':'processing_error','error':{'code':'upload_timeout','message':'Snapshot upload timed out. Try again.'}})
        except Exception:self.respond(503,{'status':'processing_error','error':{'code':'unavailable','message':'Visual answering is unavailable. OCR and history still work.'}})
        finally:
            if permit:permit.close()

    def read_text(self,automatic=False):
        received_at = memory_now()
        deadline = time.monotonic() + REQUEST_SECONDS
        trace = self.visual_trace
        trace["session"] = "denied"
        try:
            client = self.headers.get("X-Oraya-Client", "")
            self.server.room.authorize_phone(client)
            observation=self.headers.get('X-Oraya-Request','')
            trace.update(session="authorized", observation=observation)
            auto_generation=self.headers.get('X-Oraya-Automatic-Generation')
            selection=None
            if automatic:
                encoded=self.headers.get('X-Oraya-Selection','')
                if not 0<len(encoded)<=4096:raise LiveOCRError(400,'auto_metadata','Invalid automatic capture metadata.')
                try:selection=json.loads(unquote(encoded,encoding='utf-8',errors='strict'))
                except (ValueError,UnicodeError):raise LiveOCRError(400,'auto_metadata','Invalid automatic capture metadata.') from None
            requested_memory = self.headers.get("X-Oraya-Memory-Generation")
            memory_session=self.server.memory.states[client].scope.session if client in self.server.memory.states else None
            memory_blocked=automatic and not self.server.automatic.memory_allowed(client,requested_memory,memory_session)
            memory_context = None
            if requested_memory is not None and not memory_blocked:
                try:
                    self.server.memory.available()
                    self.server.memory.check_credential(client,self.memory_cookie())
                    memory_context = self.server.memory.context(client, requested_memory, self.headers.get("X-Oraya-Request", ""), self.headers.get("X-Oraya-Captured-At", ""))
                except MemoryFailure:
                    pass  # Memory metadata never prevents normal OCR.
            retained_image = None
            content_type,upload=camera_upload(self,deadline)
            def read_snapshot():
                nonlocal retained_image
                image=upload()
                trace["image"] = "received"
                if memory_context is not None:retained_image=image
                return image

            lane=self.server.inference_priority.automatic_job() if automatic else self.server.inference_priority.manual_job(deadline,lambda:self.server.automatic.interrupt(client))
            with lane:
                if automatic:selection=self.server.automatic.accept(client,auto_generation,observation,self.headers.get('X-Oraya-Captured-At',''),selection,requested_memory)
                result = self.server.ocr.execute(read_snapshot, content_type, deadline)
                trace.update(ocr="completed", validation="passed")
                if automatic:
                    self.server.automatic.check(client,auto_generation,observation)
                    dims=result.get('decoded_image',{})
                    if dims.get('width')!=selection['width'] or dims.get('height')!=selection['height'] or result.get('status') not in ('ok','empty') or not isinstance(result.get('raw_text'),str) or len(result['raw_text'].encode('utf-8'))>16384 or (result['status']=='empty' and result['raw_text']!='') or (result['status']=='ok' and not result['raw_text']):raise LiveOCRError(502,'auto_result','Automatic OCR returned an invalid or oversized result.')
                    result['worker']={**result.get('worker',{}),'capture_source':'automatic','capture_time_source':'browser_clock_untrusted','selection_measurements_source':'browser_unverified','selection':selection}
            self.server.room.authorize_phone(client)  # Do not return results to an expired/replaced phone.
            if requested_memory is not None:
                try:
                    if memory_blocked:raise MemoryFailure('auto_storage_blocked','Automatic saving is paused after a storage failure. Turn Remember off and on after fixing storage.')
                    guard=(lambda:self.server.automatic.save_guard(client,auto_generation,observation)) if automatic else None
                    if automatic:self.server.automatic.check(client,auto_generation,observation)
                    result["memory"] = self.server.memory.stage(memory_context, retained_image, content_type, result, received_at,**({'capture_guard':guard} if automatic else {}))
                except LiveOCRError:raise
                except MemoryFailure as error:
                    result["memory"] = {"status": "not-saved", "code":error.code, "message": error.message}
                    if automatic and error.code not in ('cancelled','expired','credential'):self.server.automatic.storage_failure(client,observation,requested_memory,memory_session)
                except Exception:
                    result["memory"] = {"status": "not-saved", "code":"unavailable", "message": "Text read, but not saved. Session memory is unavailable."}
                    if automatic:self.server.automatic.storage_failure(client,observation,requested_memory,memory_session)
                trace["persistence"] = "staged" if result["memory"]["status"] == "ready" else "not_saved"
            self.respond(200, result)
        except SignalError as error:
            self.respond(error.status, {"error": {"code": "phone_session", "message": error.message}})
        except LiveOCRError as error:
            self.respond(error.status, {**error.details, "error": {"code": error.code, "message": error.message}})
        except TimeoutError:
            self.respond(408, {"error": {"code": "upload_timeout", "message": "Snapshot upload timed out. Check Wi-Fi and try again."}})
        except OSError:
            self.respond(503, {"error": {"code": "unavailable", "message": "Text reading is unavailable. Check the laptop server and try again."}})
        except Exception:
            # Do not let unexpected worker/storage exceptions print content in a traceback.
            self.respond(503, {"error": {"code": "worker_failed", "message": "Text reading failed on the laptop. Manual reading remains available; try a fresh image."}})


class LocalServer(ThreadingHTTPServer):
    # HTTPServer's SO_REUSEADDR allows competing listeners on Windows. A newly
    # launched server can otherwise share the port with an obsolete server.
    allow_reuse_address = False
    allow_reuse_port = False

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def service_actions(self):
        if hasattr(self, "room"):
            self.room.discard_idle_frame()
        if hasattr(self, "dashboard"):
            self.dashboard.prune_questions()

    def server_close(self):
        if hasattr(self,"stream_memory"):self.stream_memory.close()
        if hasattr(self,"history_answers"):self.history_answers.close()
        if hasattr(self,"semantic"):self.semantic.close()
        if hasattr(self, "visual"):self.visual.close()
        if hasattr(self, "ocr"):
            self.ocr.close()
        if hasattr(self, "memory"): self.memory.close()
        super().server_close()


def make_server(host, port, advertise_ip, certificate, key, token, ocr_service=None, memory_service=None, visual_service=None, hosted_settings=None, proxy_mode=False, allowed_hosts=None, stream_detector=None):
    address = None
    if not proxy_mode:
        address = ipaddress.ip_address(advertise_ip)
        if address.version != 4 or not address.is_private:
            raise ValueError("--lan-ip must be a local/private IPv4 address")
        # Read only the public certificate metadata; fail instead of printing a URL
        # whose IP is missing from the certificate's Subject Alternative Name.
        names = ssl._ssl._test_decode_cert(str(certificate)).get("subjectAltName", ())
        if ("IP Address", str(address)) not in names:
            raise ValueError("The certificate does not cover --lan-ip. Generate a certificate for this IP.")
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(certificate, key)
    server = LocalServer((host, port), Handler)
    server.daemon_threads = True
    server.visual_diagnostics = os.environ.get("ORAYA_VISUAL_DIAGNOSTICS") == "1"
    if not proxy_mode:
        server.socket = context.wrap_socket(server.socket, server_side=True)
    server.memory = memory_service if memory_service is not None else MemoryManager()
    server.room = Room()
    server.automatic=AutomaticAccess()
    server.dashboard=DashboardAccess(server.room,lambda:server.memory)
    server.room.on_viewer_remove=server.dashboard.disconnect
    server.inference_priority=InferencePriority()
    server.semantic=SemanticService(lambda:server.memory,server.room,server.inference_priority)
    server.hosted=HostedAccess(hosted_settings or Settings())
    def phone_removed(client):
        server.stream_memory.revoke(client)
        server.memory.invalidate(client);server.hosted.revoke(client);server.history_answers.revoke(client);server.automatic.revoke(client);server.dashboard.disconnect(client)
    server.phone_removed=phone_removed
    server.room.on_remove = server.phone_removed
    server.phone_ip = str(address) if address else None
    server.room_token = token
    server.proxy_mode = proxy_mode
    server.ocr = ocr_service if ocr_service is not None else OCRService()

    def archived(client):
        server.dashboard.history_changed(client)
        server.semantic.notify_saved(client)

    server.stream_memory=StreamMemory(lambda:server.memory,server.ocr,server.inference_priority,archived,detector=stream_detector)

    def share_stopped(client,share):
        server.stream_memory.stop(client,share)
        server.dashboard.stop_native_share(client,share)

    server.room.on_native_frame=server.stream_memory.offer
    server.room.on_native_share_stop=share_stopped
    gate=getattr(server.ocr,'gate',None)
    settings=server.hosted.settings
    server.visual=visual_service or VisualService(provider=(GeminiProvider(settings) if getattr(settings,'provider','OpenAI')=='Gemini' else OpenAIProvider(settings)) if settings.enabled else None,gate=gate if isinstance(gate,type(threading.Lock())) else None,allow_external=settings.enabled)
    server.history_answers=HistoryAnswerService(lambda:server.memory,server.room,server.visual.provider,settings if getattr(settings,'provider','OpenAI')=='Gemini' else Settings(),server.visual.gate)
    if proxy_mode:
        server.allowed_hosts = {name.strip().lower() for name in (allowed_hosts or "").split(",") if name.strip()}
        server.allowed_hosts.update({"localhost:8080", "127.0.0.1:8080"})
        if not server.allowed_hosts:
            server.server_close()
            raise ValueError("ORAYA_ALLOWED_HOSTS must contain the public hostname")
    else:
        server.allowed_hosts = {f"{name}:{server.server_port}" for name in (str(address), "127.0.0.1", "localhost")}
    return server


def main():
    logging.basicConfig(level=logging.WARNING)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lan-ip", default=None, help="Laptop Wi-Fi IPv4 address covered by the certificate (local mode)")
    parser.add_argument("--host", default="0.0.0.0", choices=("0.0.0.0", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=8443)
    parser.add_argument("--cert-dir", type=Path, default=ROOT / "certs")
    parser.add_argument("--room", default=None, help="Optional pairing code of at least 16 characters; otherwise generated")
    parser.add_argument("--room-file", type=Path, default=None, help="Read private pairing token from a file (deployment mode)")
    parser.add_argument("--proxy-mode", action="store_true", help="Serve plain HTTP only behind a trusted HTTPS reverse proxy")
    parser.add_argument("--allowed-hosts", default=None, help="Comma-separated public Host values accepted behind the proxy")
    parser.add_argument("--memory-retention-hours", type=int, choices=range(1,169), default=24, metavar="1..168", help="Fixed live-session retention; default 24 hours")
    parser.add_argument("--enable-live-memory", action="store_true", help="Explicitly connect to MySQL for opt-in phone memory")
    parser.add_argument("--preserve-expired-memory", action="store_true", help="Keep expired rows and files without making them accessible")
    parser.add_argument("--db-host", default=os.environ.get("ORAYA_DB_HOST", "127.0.0.1"))
    parser.add_argument("--db-port", type=int, default=int(os.environ.get("ORAYA_DB_PORT", "3306")))
    parser.add_argument("--db-user", default=os.environ.get("ORAYA_DB_USER", "oraya_app"))
    parser.add_argument("--db-name", default=os.environ.get("ORAYA_DB_NAME", "oraya"))
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    proxy_mode = args.proxy_mode or os.environ.get("ORAYA_PROXY_MODE") == "1"
    room_file = args.room_file or (Path(os.environ["ORAYA_ROOM_TOKEN_FILE"]) if os.environ.get("ORAYA_ROOM_TOKEN_FILE") else None)
    if room_file:
        try: token = room_file.read_text(encoding="ascii").strip()
        except (OSError, UnicodeError): parser.error("Could not read private room token file")
    else: token = args.room or secrets.token_urlsafe(24)
    if len(token) < 16 or not token.isascii():
        parser.error("--room must contain at least 16 ASCII characters")
    if not proxy_mode and not args.lan_ip:
        parser.error("--lan-ip is required in local HTTPS mode")
    if room_file and args.room:
        parser.error("Use either --room or --room-file, not both")
    server = None
    try:
        retention = int(os.environ.get("ORAYA_MEMORY_RETENTION_HOURS", str(args.memory_retention_hours)))
        if not 1 <= retention <= 168: raise ValueError("ORAYA_MEMORY_RETENTION_HOURS must be from 1 to 168")
        enabled_memory = args.enable_live_memory or os.environ.get("ORAYA_ENABLE_LIVE_MEMORY") == "1"
        hosted_settings = Settings.from_environment()
        # The provider retains the key in memory. Local OCR and embedding workers
        # have no reason to inherit the credentials used to start the server.
        for name in ("GEMINI_API_KEY", "ORAYA_GEMINI_API_KEY_FILE"):
            os.environ.pop(name, None)
        password_file = os.environ.pop("ORAYA_DB_PASSWORD_FILE", None)
        password = os.environ.pop("ORAYA_DB_PASSWORD", None)
        server = make_server(args.host, args.port, args.lan_ip,
                             args.cert_dir / "server.pem", args.cert_dir / "server-key.pem", token,hosted_settings=hosted_settings,proxy_mode=proxy_mode,allowed_hosts=args.allowed_hosts or os.environ.get("ORAYA_ALLOWED_HOSTS"))
        if enabled_memory:
            connection = None
            connection_options = {}
            try:
                import mysql.connector
                from getpass import getpass
                if password_file:
                    password = Path(password_file).read_text(encoding="utf-8").strip()
                if password is None:
                    password = getpass("MySQL application account password: ")
                connection_options = dict(host=args.db_host, port=args.db_port, user=args.db_user,
                                          password=password, database=args.db_name, charset="utf8mb4", time_zone="+00:00",
                                          connection_timeout=5, read_timeout=5, write_timeout=5, autocommit=False)
                if os.environ.get("ORAYA_DB_SSL_CA"):
                    connection_options.update(ssl_ca=os.environ["ORAYA_DB_SSL_CA"], ssl_verify_cert=True, ssl_verify_identity=True)
                connection = mysql.connector.connect(**connection_options)
                cursor = connection.cursor()
                cursor.execute("SET SESSION innodb_lock_wait_timeout=3")
                cursor.close()
                server.memory = MemoryManager(MySQLMemoryStore(connection,retention_hours=retention))
                if not args.preserve_expired_memory:
                    server.memory.start_maintenance()
                server.room.on_remove = server.phone_removed
                print("Live memory configured; phone consent is still off by default.", flush=True)
            except Exception:
                if connection is not None:
                    try: connection.close()
                    except Exception: pass
                print("Live memory unavailable. OCR remains available. Check MySQL configuration locally.", flush=True)
            finally:
                connection_options.pop("password", None)
                password = None
        if proxy_mode:
            print("Oraya backend is listening behind its HTTPS reverse proxy.", flush=True)
        else:
            print(f"Phone: https://{args.lan_ip}:{args.port}/phone", flush=True)
            print(f"Laptop: https://localhost:{args.port}/viewer", flush=True)
        if not proxy_mode and sys.stdout.isatty():
            print("Private pairing links for this local terminal only; do not record or share:", flush=True)
            print(f"https://{args.lan_ip}:{args.port}/phone?room={quote(token)}", flush=True)
            print(f"https://localhost:{args.port}/viewer?room={quote(token)}", flush=True)
        else:
            print("Pairing links suppressed in captured output. Use the existing private paired links or launch interactively.", flush=True)
        if not proxy_mode: print("Keep both pages open in the foreground. Ctrl+C stops this server. No recording or external relay.", flush=True)
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        print("\nServer stopped.")
    except (OSError, ValueError) as error:
        parser.exit(1, f"Cannot start Oraya server: {error}\nSee README.md or deploy/DEPLOYMENT.md.\n")
    finally:
        if server is not None:
            server.server_close()


if __name__ == "__main__":
    main()
