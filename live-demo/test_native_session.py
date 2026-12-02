"""Real local HTTPS with deterministic time, memory SQL double and no Google calls."""

import base64
from io import BytesIO
import json
import ssl
import tempfile
import threading
import time
import unittest
from dataclasses import replace
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen
from uuid import uuid4
from unittest.mock import Mock, patch

from gemini_visual import Settings
from live_memory import MemoryManager, MySQLMemoryStore, iso, now
from live_ocr import LiveOCRError
from server import NATIVE_IDLE_SECONDS, ROOT, make_server
from test_gemini_visual import document
from test_live_memory import FakeConnection, image, result
from visual_answering import VISUAL_INTENT_PROMPTS


class NativeSessionHttpsTests(unittest.TestCase):
    def setUp(self):
        self.clock = 0
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        memory = MemoryManager(MySQLMemoryStore(FakeConnection(), Path(folder.name) / "data/live_memory"))
        ocr = Mock()
        ocr.execute.side_effect = lambda body, *args, **kwargs: body() and result("Saved local text")
        self.server = make_server(
            "127.0.0.1", 0, "127.0.0.1", ROOT / "certs/server.pem", ROOT / "certs/server-key.pem",
            "oraya-native-test-token", ocr_service=ocr, memory_service=memory,
            hosted_settings=Settings(True, api_key="LOCAL_TEST_PROVIDER_KEY"),
            stream_detector=lambda jpeg: [{"object": "sign", "location": "center", "evidence": "Locally detected sign."}],
        )
        self.server.room.clock = lambda: self.clock
        self.server.visual.provider.transport = self.provider_reply
        self.provider_calls = 0
        self.base = f"https://127.0.0.1:{self.server.server_port}"
        self.context = ssl.create_default_context(cadata=(ROOT / "certs/oraya-local-ca.crt").read_bytes())
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(self.server.memory.close)
        self.addCleanup(self.server.semantic.close)
        self.addCleanup(thread.join, 5)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def provider_reply(self, *args):
        self.provider_calls += 1
        self.clock += 9
        return 200, json.dumps(document()).encode()

    def post(self, path, data, *, client=None, cookie=None, extra=None, expected=200):
        raw = isinstance(data, bytes)
        headers = {
            "Authorization": "Bearer oraya-native-test-token", "X-Oraya-Native": "react-native",
            "Content-Type": "image/png" if raw else "application/json",
        }
        if client:
            headers["X-Oraya-Client"] = client
        if cookie:
            headers["Cookie"] = cookie
        headers.update(extra or {})
        request = Request(self.base + path, data=data if raw else json.dumps(data).encode(), headers=headers)
        try:
            reply = urlopen(request, context=self.context, timeout=5)
        except HTTPError as error:
            reply = error
        with reply:
            response = reply.read() if reply.headers.get_content_maintype() == "image" else json.load(reply)
            self.assertEqual(reply.status, expected, response)
            return response, reply.headers

    def join(self, cookie=None, expected=200):
        return self.post("/api/join", {"role": "phone"}, cookie=cookie, expected=expected)[0]

    def visual_answer(self, client, *, cookie=None, extra=None, expected=200):
        headers = {
            "X-Oraya-Captured-At": iso(now()), "X-Oraya-Request": str(uuid4()),
            "X-Oraya-Question": "What%20is%20in%20this%20image%3F", "X-Oraya-Language": "en",
        }
        headers.update(extra or {})
        return self.post("/api/visual-answer", image(), client=client, cookie=cookie, extra=headers, expected=expected)[0]

    def test_laptop_timeline_auto_grants_on_native_recovery_without_sharing_answers(self):
        phone = self.join()["clientId"]
        _, headers = self.post("/api/memory/recover", {}, client=phone, extra={"X-Oraya-Auto-Viewer-History": "1"})
        cookie = headers["Set-Cookie"].split(";", 1)[0]
        with self.server.room.lock:
            remote = self.server.room.join("viewer", local_viewer=False)["clientId"]
        self.assertFalse(self.stream_events(remote)["dashboard"]["history_allowed"])
        with self.server.room.lock:
            self.server.room.leave(remote)
        viewer = self.post("/api/join", {"role": "viewer"}, extra={"Origin": self.base})[0]["clientId"]
        dashboard = self.stream_events(viewer)["dashboard"]
        self.assertTrue(dashboard["history_allowed"])
        self.assertFalse(dashboard["activity_allowed"])
        self.assertEqual(dashboard["native_camera"], "off")
        data = {"revision": dashboard["revision"], "keyword": "", "start": None, "end": None,
                "anchor": None, "cursor": None}
        self.post("/api/dashboard/history", data, client=viewer, extra={"Origin": self.base})
        self.post("/api/dashboard/release", {"viewer_reference": dashboard["viewer_reference"]},
                  client=phone, cookie=cookie)
        self.assertFalse(self.stream_events(viewer)["dashboard"]["history_allowed"])
        self.post("/api/dashboard/history", data, client=viewer, extra={"Origin": self.base}, expected=403)
        self.post("/api/leave", {"clientId": viewer}, extra={"Origin": self.base})
        replacement = self.post("/api/join", {"role": "viewer"}, extra={"Origin": self.base})[0]["clientId"]
        self.assertFalse(self.stream_events(replacement)["dashboard"]["history_allowed"])

    def test_native_video_requires_explicit_start_and_keeps_history_permission_separate(self):
        phone = self.join()["clientId"]
        viewer = self.post("/api/join", {"role": "viewer"}, extra={"Origin": self.base})[0]["clientId"]
        share = str(uuid4())
        session = str(uuid4())
        offer = {"type": "offer", "shareId": share, "session": session,
                 "description": {"type": "offer", "sdp": "v=0\r\nm=video 9 UDP/TLS/RTP/SAVPF 96\r\n"}}
        signal = lambda message, expected=200: self.post("/api/signal", {"clientId": phone, "message": message}, client=phone, expected=expected)
        signal(offer, 409)
        self.post("/api/signal", {"clientId": phone, "message": {"type": "camera-started", "shareId": share}}, expected=403)
        self.assertTrue(signal({"type": "camera-started", "shareId": share})[0]["viewerPresent"])
        audio = {**offer, "description": {"type": "offer", "sdp": offer["description"]["sdp"] + "m=audio 9 RTP/AVP 0\r\n"}}
        signal(audio, 400)
        signal(offer)
        offer_received = self.stream_events(viewer)
        self.assertEqual(offer_received["publisher"], "android")
        self.assertTrue(offer_received["nativeSharing"])
        self.assertFalse(offer_received["dashboard"]["history_allowed"])
        self.assertEqual(offer_received["events"][-1], {key: value for key, value in offer.items() if key != "shareId"})

        candidate = {"type": "candidate", "session": session,
                     "candidate": {"candidate": "candidate:loopback", "sdpMid": "0", "sdpMLineIndex": 0}}
        answer = {"type": "answer", "session": session, "description": {"type": "answer", "sdp": offer["description"]["sdp"]}}
        for event in (candidate, answer):
            self.post("/api/signal", {"clientId": viewer, "message": event}, extra={"Origin": self.base})
        self.assertEqual(self.stream_events(phone)["events"], [candidate, answer])

        local, _ = self.post("/api/read-text", image(), client=phone)
        self.assertEqual(local["raw_text"], "Saved local text")
        self.assertEqual(self.visual_answer(phone, expected=403)["error"]["code"], "consent_required")
        self.post("/api/visual-consent", {"enabled": True, "provider": "Gemini"}, client=phone)
        with patch.object(self.server.visual.provider, "transport", return_value=(200, json.dumps(document()).encode())):
            self.assertEqual(self.visual_answer(phone)["status"], "answered")
        self.assertTrue(self.stream_events(phone)["shareActive"])
        approval = {"viewer_reference": offer_received["dashboard"]["viewer_reference"], "history": True, "activity": False, "during_native_share": True}
        _, headers = self.post("/api/memory/recover", {}, client=phone)
        cookie = headers["Set-Cookie"].split(";", 1)[0]
        self.post("/api/dashboard/control", approval, client=phone, cookie=cookie)
        self.assertTrue(self.stream_events(viewer)["dashboard"]["history_allowed"])
        signal({"type": "camera-stopped", "shareId": share})
        after = self.stream_events(viewer)
        self.assertFalse(after["nativeSharing"])
        traced = after["streamTrace"]
        self.assertEqual({row["stream"] for row in traced}, {share})
        self.assertTrue(any(row["peer"] == session and row["event"] == "answer_received" for row in traced))
        self.assertEqual(traced[-1]["reason"], "phone_camera_stopped")
        self.assertNotIn("sdp", json.dumps(traced))
        self.assertFalse(after["dashboard"]["history_allowed"])
        self.assertEqual(after["events"], [{"type": "camera-stopped"}])
        self.post("/api/dashboard/control", approval, client=phone, cookie=cookie, expected=403)

    def test_native_video_lease_expiry_and_viewer_replacement_only_stop_streaming(self):
        phone = self.join()["clientId"]
        viewer = self.post("/api/join", {"role": "viewer"}, extra={"Origin": self.base})[0]["clientId"]
        signal = lambda share: self.post("/api/signal", {
            "clientId": phone, "message": {"type": "camera-started", "shareId": share}}, client=phone)
        signal(str(uuid4()))
        self.clock += 7
        self.assertTrue(self.stream_events(viewer)["nativeSharing"])
        self.clock += 6
        expired = self.stream_events(viewer)
        self.assertFalse(expired['nativeSharing'])
        self.assertEqual(expired['streamTrace'][-1]['reason'], 'native_share_lease_expired')
        self.assertFalse(self.stream_events(phone)["shareActive"])
        signal(str(uuid4()))
        self.post("/api/leave", {"clientId": viewer}, extra={"Origin": self.base})
        self.assertFalse(self.stream_events(phone)["shareActive"])
        replacement = self.post("/api/join", {"role": "viewer"}, extra={"Origin": self.base})[0]["clientId"]
        replacing = self.stream_events(replacement)
        self.assertFalse(replacing['nativeSharing'])
        self.assertNotIn('streamTrace', replacing)

    def stream_events(self, client):
        request = Request(self.base + "/api/events?client=" + quote(client),
                          headers={"Authorization": "Bearer oraya-native-test-token"})
        with urlopen(request, context=self.context, timeout=5) as reply:
            return json.load(reply)

    def test_question_photo_is_transient_and_requires_marker_and_native_viewer_approval(self):
        from PIL import Image
        from dashboard_access import QUESTION_FRAME_TTL

        phone = self.join()["clientId"]
        viewer_headers = {"Origin": self.base}
        viewer = self.post("/api/join", {"role": "viewer"}, extra=viewer_headers)[0]["clientId"]
        share = str(uuid4())
        self.post("/api/visual-consent", {"enabled": True, "provider": "Gemini"}, client=phone)
        self.post("/api/signal", {"clientId": phone, "message": {
            "type": "camera-started", "shareId": share, "transport": "jpeg",
        }}, client=phone)
        provider_clock = [0]
        dashboard_clock = [100]
        self.server.visual.provider.clock = lambda: provider_clock[0]
        self.server.dashboard.clock = lambda: dashboard_clock[0]
        marker = {"X-Oraya-Voice-Fallback": "1", "X-Oraya-Dashboard-Question-Frame": "1"}

        with patch.object(self.server.visual.provider, "transport", return_value=(200, json.dumps(document()).encode())):
            private = self.visual_answer(phone, extra=marker)["capture_reference"]["request_id"]
            dashboard = self.stream_events(viewer)["dashboard"]
            self.assertEqual(dashboard["questions"], [])
            self.assertEqual(self.server.dashboard.question_frames, {})
            private_image = {"revision": dashboard["revision"], "request_id": private}
            self.post("/api/dashboard/question-image", private_image, client=viewer, extra=viewer_headers, expected=403)

            approved = self.post("/api/dashboard/control", {"viewer_reference": dashboard["viewer_reference"],
                "history": False, "activity": True, "during_native_share": True}, client=phone)[0]
            provider_clock[0] += 61
            legacy = self.visual_answer(phone, extra={"X-Oraya-Voice-Fallback": "1"})["capture_reference"]["request_id"]
            self.post("/api/dashboard/question-image", {"revision": approved["revision"], "request_id": legacy},
                      client=viewer, extra=viewer_headers, expected=410)

            provider_clock[0] += 61
            request_id = self.visual_answer(phone, extra=marker)["capture_reference"]["request_id"]

        request = {"revision": approved["revision"], "request_id": request_id}
        dashboard = self.stream_events(viewer)["dashboard"]
        self.assertTrue(dashboard["questions"][0]["has_question_frame"])
        self.assertFalse(dashboard["questions"][1]["has_question_frame"])
        self.assertEqual(self.stream_events(phone)["dashboard"]["questions"], [])
        self.post("/api/dashboard/question-image", request, client=phone, expected=403)
        jpeg, headers = self.post("/api/dashboard/question-image", request, client=viewer, extra=viewer_headers)
        self.assertEqual(headers.get_content_type(), "image/jpeg")
        self.assertIn("no-store", headers["Cache-Control"])
        self.assertLessEqual(len(jpeg), 96 * 1024)
        with Image.open(BytesIO(jpeg)) as thumbnail:
            self.assertLessEqual(max(thumbnail.size), 320)

        dashboard_clock[0] += QUESTION_FRAME_TTL + 1
        self.post("/api/dashboard/question-image", request, client=viewer, extra=viewer_headers, expected=410)
        self.assertFalse(self.stream_events(viewer)["dashboard"]["questions"][0]["has_question_frame"])
        self.assertEqual(self.server.dashboard.question_frames, {})
        self.assertEqual(self.server.memory.store.connection.rows, {})
        self.post("/api/signal", {"clientId": phone, "message": {
            "type": "camera-stopped", "shareId": share, "transport": "jpeg",
        }}, client=phone)
        self.post("/api/dashboard/question-image", request, client=viewer, extra=viewer_headers, expected=403)
        self.assertEqual(self.stream_events(viewer)["dashboard"]["questions"], [])

    def test_live_frames_save_only_after_consent_and_support_voice_dashboard_flow(self):
        from PIL import Image, ImageDraw
        phone = self.join()["clientId"]
        viewer = self.post("/api/join", {"role": "viewer"}, extra={"Origin": self.base})[0]["clientId"]
        _, headers = self.post("/api/memory/recover", {}, client=phone)
        cookie = headers["Set-Cookie"].split(";", 1)[0]
        self.post("/api/stream-memory/control", {"enabled": True}, client=phone, cookie=cookie, expected=403)
        self.post("/api/memory/control", {"enabled": True}, client=phone, cookie=cookie)
        share = str(uuid4())
        def signal(kind):
            return self.post("/api/signal", {"clientId": phone, "message": {
                "type": kind, "shareId": share, "transport": "jpeg",
            }}, client=phone)
        signal("camera-started")
        self.server.stream_memory.sample_seconds = 0
        fixture = Image.new("RGB", (32, 24), "white")
        draw = ImageDraw.Draw(fixture)
        for x in range(0, 32, 8):
            for y in range(0, 24, 8):
                draw.rectangle((x, y, x+3, y+3), fill="black")
        pixels = BytesIO()
        fixture.save(pixels, "JPEG")
        jpeg = pixels.getvalue()
        def send_frame(sequence):
            data = {"timestamp": int(time.time() * 1000), "sequence": sequence, "jpeg": base64.b64encode(jpeg).decode()}
            self.assertTrue(self.post("/api/camera/frame", data, client=phone, extra={"X-Oraya-Share": share})[0]["accepted"])
            self.clock += 0.1

        send_frame(1)
        first = self.stream_events(viewer)["dashboard"]
        self.assertFalse(first["archive"]["enabled"])
        self.assertEqual(first["questions"], [])
        self.assertEqual(self.server.ocr.execute.call_count, 0)
        self.post("/api/stream-memory/control", {"enabled": True}, client=phone, cookie=cookie)
        send_frame(2)
        deadline = time.monotonic() + 4
        while self.server.stream_memory.status(phone)["saved"] != 1 and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertEqual(self.server.stream_memory.status(phone)["saved"], 1)
        download = Request(self.base + f"/api/camera/frame?client={viewer}&share={share}&after=0",
                           headers={"Authorization": "Bearer oraya-native-test-token"})
        with urlopen(download, context=self.context, timeout=5) as reply:
            self.assertEqual(reply.read(), jpeg)
        access = {"viewer_reference": first["viewer_reference"], "history": True,
                  "activity": True, "during_native_share": True}
        approved = self.post("/api/dashboard/control", access, client=phone, cookie=cookie)[0]
        filters = {"revision": approved["revision"], "keyword": "", "start": None,
                   "end": None, "anchor": None, "cursor": None}
        timeline = self.post("/api/dashboard/history", filters, client=viewer, extra={"Origin": self.base})[0]["entries"]
        self.assertEqual(len(timeline), 1)
        capture = timeline[0]
        self.assertEqual(capture["capture_source"], "automatic")
        self.assertEqual(capture["raw_ocr_text"], "Saved local text")
        self.assertEqual(capture["visual_objects"][0]["object"], "sign")
        consent = self.post("/api/history-answer/consent", {"enabled": True, "provider": "Gemini"},
                            client=phone, cookie=cookie)[0]
        question = {"question": "What did the sign with local text say?", "request_id": str(uuid4()),
                    "start": None, "end": None, "language": "en", "generation": consent["generation"]}
        observation = capture["observation_identity"]
        expected = "The sign said Saved local text."
        def respond(method, path, body, headers, budget, cancelled, permit):
            with permit.send_guard():
                supplied = json.loads(json.loads(body)["contents"][0]["parts"][0]["text"])["untrusted_selected_ocr"]
                self.assertEqual([row["observation"] for row in supplied], [observation])
                self.assertEqual(supplied[0]["text"], "Saved local text")
            result = {"status": "answered", "answer": expected, "citations": [observation], "limitations": []}
            return 200, json.dumps({"candidates": [{"finishReason": "STOP", "content": {
                "parts": [{"text": json.dumps(result)}],
            }}]}).encode()
        with patch.object(self.server.visual.provider, "transport", side_effect=respond) as provider:
            reply, _ = self.post("/api/history-answer/voice", question, client=phone, cookie=cookie)
            self.assertEqual(reply["answer"], expected)
            provider.assert_called_once()
        dashboard = self.stream_events(viewer)["dashboard"]
        self.assertEqual(dashboard["questions"][0]["question"], question["question"])
        self.assertEqual(dashboard["questions"][0]["answer"], expected)
        self.assertEqual(self.stream_events(phone)["dashboard"]["questions"], [])
        self.assertTrue(self.stream_events(phone)["shareActive"])
        signal("camera-stopped")
        stopped = self.stream_events(viewer)["dashboard"]
        self.assertEqual(stopped["questions"], [])
        self.assertFalse(stopped["history_allowed"])
        self.assertFalse(stopped["activity_allowed"])

    def test_stable_native_request_requires_separate_explicit_gemini_consent(self):
        client = self.join()["clientId"]
        _, headers = self.post("/api/memory/recover", {}, client=client)
        cookie = headers["Set-Cookie"].split(";", 1)[0]
        self.post("/api/memory/control", {"enabled": True}, client=client, cookie=cookie)
        self.assertEqual(self.visual_answer(client, expected=403)["error"]["code"], "consent_required")
        wrong_provider, _ = self.post("/api/visual-consent", {"enabled": True, "provider": "OpenAI"}, client=client, expected=403)
        self.assertEqual(wrong_provider["error"]["code"], "provider_consent")
        self.assertEqual(self.provider_calls, 0)

        consent, _ = self.post("/api/visual-consent", {"enabled": True, "provider": "Gemini"}, client=client)
        self.assertTrue(consent["consent"])
        self.assertEqual(self.visual_answer(client)["status"], "answered")
        self.assertEqual(self.provider_calls, 1)

        withdrawn, _ = self.post("/api/visual-consent", {"enabled": False, "provider": "Gemini"}, client=client)
        self.assertFalse(withdrawn["consent"])
        self.assertEqual(self.visual_answer(client, expected=403)["error"]["code"], "consent_required")
        self.assertEqual(self.provider_calls, 1)

    def test_native_compatibility_requires_native_session_and_request(self):
        browser = {"Origin": self.base}
        client = self.post("/api/join", {"role": "phone"}, extra=browser)[0]["clientId"]
        self.post("/api/visual-consent", {"enabled": True, "provider": "Gemini"}, client=client, extra=browser)
        self.assertEqual(self.visual_answer(client, extra=browser, expected=403)["error"]["code"], "consent_required")
        self.assertEqual(self.visual_answer(client, expected=403)["error"]["code"], "consent_required")
        self.post("/api/leave", {"clientId": client}, extra=browser)

        client = self.join()["clientId"]
        consent, _ = self.post("/api/visual-consent", {"enabled": True, "provider": "Gemini"}, client=client)
        self.assertEqual(self.visual_answer(client, extra=browser, expected=403)["error"]["code"], "consent_required")
        for generation in ("", str(consent["generation"] - 1)):
            response = self.visual_answer(client, extra={"X-Oraya-Hosted-Generation": generation}, expected=403)
            self.assertEqual(response["error"]["code"], "consent_required")
        self.assertEqual(self.provider_calls, 0)

    def test_short_spoken_surroundings_request_matches_button_at_gemini(self):
        client = self.join()["clientId"]
        voice_header = {"X-Oraya-Question": quote("describe the surroundings")}
        self.assertEqual(self.visual_answer("expired-test-client", extra=voice_header, expected=410)["error"]["code"], "phone_session")
        self.assertEqual(self.visual_answer(client, extra=voice_header, expected=403)["error"]["code"], "consent_required")
        self.post("/api/visual-consent", {"enabled": True, "provider": "Gemini"}, client=client)
        provider = self.server.visual.provider
        provider.clock = lambda: self.clock
        provider.transport = Mock(wraps=self.provider_reply)
        invalid_image, _ = self.post("/api/visual-answer", b"not an image", client=client, extra={
            **voice_header, "X-Oraya-Request": str(uuid4()), "X-Oraya-Captured-At": iso(now()),
        }, expected=422)
        self.assertEqual(invalid_image["error"]["code"], "invalid_image")
        self.assertEqual(self.provider_calls, 0)

        button = self.visual_answer(client, extra={"X-Oraya-Question": quote(
            "Describe the surroundings in this image, including nearby objects and any visible text."
        )})
        self.assertEqual(button["status"], "answered")

        for phrase in ("describe surroundings", "describe the surroundings"):
            with self.subTest(phrase=phrase):
                self.clock += 60
                voice = self.visual_answer(client, extra={"X-Oraya-Question": quote(phrase)})
                self.assertEqual(voice["status"], "answered")
                self.assertEqual(voice["answer"], button["answer"])
                self.assertEqual(set(voice), set(button))
                self.assertEqual(voice["visual_observations"], button["visual_observations"])
                self.assertEqual(provider.transport.call_args.args[:3], provider.transport.call_args_list[0].args[:3])
        self.assertEqual(self.provider_calls, 3)

        for phrase in ("describe the surroundings yesterday", "can you describe surroundings and identify who is here", "describe surrounding houses"):
            with self.subTest(phrase=phrase):
                blocked = self.visual_answer(client, extra={"X-Oraya-Question": quote(phrase)})
                self.assertEqual(blocked["status"], "unsupported_request")
                self.assertEqual(blocked["answer"], "")
        self.assertEqual(self.provider_calls, 3)

    def test_polite_surroundings_request_uses_the_selected_response_language(self):
        client = self.join()["clientId"]
        self.post("/api/visual-consent", {"enabled": True, "provider": "Gemini"}, client=client)
        provider = self.server.visual.provider
        provider.clock = lambda: self.clock
        provider.transport = Mock(wraps=self.provider_reply)
        headers = {"X-Oraya-Language": "fr", "X-Oraya-Question": quote(
            "Décris cette image, y compris les objets proches et le texte visible."
        )}
        button = self.visual_answer(client, extra=headers)
        self.assertEqual(button["status"], "answered")

        self.server.visual_diagnostics = True
        self.clock += 60
        phrase = "can you please describe our surroundings"
        with self.assertLogs("server", level="WARNING") as logs:
            spoken = self.visual_answer(client, extra={**headers, "X-Oraya-Question": quote(phrase)})
        self.assertEqual(spoken["status"], "answered")
        self.assertEqual(spoken["response_language"], "fr")
        self.assertEqual(provider.transport.call_args.args[:3], provider.transport.call_args_list[0].args[:3])
        self.assertIn("question_policy=surroundings_alias language=fr", logs.output[0])
        self.assertNotIn(phrase, logs.output[0])

    def test_explicit_visual_intents_use_the_same_canonical_request_as_manual_buttons(self):
        client = self.join()["clientId"]
        self.post("/api/visual-consent", {"enabled": True, "provider": "Gemini"}, client=client)
        self.server.visual_diagnostics = True
        provider = self.server.visual.provider
        provider.clock = lambda: self.clock
        provider.settings = replace(provider.settings, max_requests=8)
        provider.transport = Mock(wraps=self.provider_reply)
        for intent, prompts in VISUAL_INTENT_PROMPTS.items():
            for language, prompt in prompts.items():
                with self.subTest(intent=intent, language=language):
                    headers = {"X-Oraya-Question": quote(prompt), "X-Oraya-Language": language}
                    with self.assertLogs("server", level="WARNING") as logs:
                        self.clock += 60
                        button = self.visual_answer(client, extra=headers)
                        self.clock += 60
                        voice = self.visual_answer(client, extra={**headers, "X-Oraya-Visual-Intent": intent})
                    self.assertEqual(button["status"], "answered")
                    self.assertEqual(voice["status"], "answered")
                    self.assertEqual(voice["response_language"], language)
                    self.assertEqual(voice["answer"], button["answer"])
                    self.assertEqual(set(voice), set(button))
                    self.assertEqual(voice["visual_observations"], button["visual_observations"])
                    first, second = provider.transport.call_args_list[-2:]
                    self.assertEqual(first.args[:3], second.args[:3])
                    self.assertIn("visual_intent=legacy", logs.output[0])
                    self.assertIn(f"visual_intent={intent} gemini=answered", logs.output[1])
                    self.assertNotIn(prompt, "\n".join(logs.output))
        self.assertEqual(self.provider_calls, 8)

    def test_explicit_visual_intent_cannot_bypass_request_validation_or_consent(self):
        client = self.join()["clientId"]
        intent = "describe_surroundings"
        headers = {"X-Oraya-Visual-Intent": intent, "X-Oraya-Question": quote(VISUAL_INTENT_PROMPTS[intent]["en"])}
        for unauthorized_client, status, code in (("expired-test-client", 410, "phone_session"),
                                                   (client, 403, "consent_required")):
            self.assertEqual(self.visual_answer(unauthorized_client, extra=headers, expected=status)["error"]["code"], code)
        permission, _ = self.post("/api/visual-consent", {"enabled": True, "provider": "Gemini"}, client=client)
        invalid_requests = (
            ({"X-Oraya-Visual-Intent": ""}, "visual_intent"),
            ({"X-Oraya-Visual-Intent": "arbitrary_question"}, "visual_intent"),
            ({"X-Oraya-Visual-Intent": f"{intent}, {intent}"}, "visual_intent"),
            ({"X-Oraya-Visual-Intent": "check_visible_obstacles"}, "visual_intent_conflict"),
            ({"X-Oraya-Question": quote("Describe the surroundings yesterday.")}, "visual_intent_conflict"),
            ({"X-Oraya-Language": "fr"}, "visual_intent_conflict"),
            ({"X-Oraya-Native": "", "Origin": self.base,
              "X-Oraya-Hosted-Generation": str(permission["generation"])}, "visual_intent"),
        )
        for overrides, code in invalid_requests:
            with self.subTest(overrides=overrides):
                response = self.visual_answer(client, extra={**headers, **overrides}, expected=400)
                self.assertEqual(response["error"]["code"], code)
        invalid_image, _ = self.post("/api/visual-answer", b"not an image", client=client, extra={
            **headers, "X-Oraya-Request": str(uuid4()), "X-Oraya-Captured-At": iso(now()),
        }, expected=422)
        self.assertEqual(invalid_image["error"]["code"], "invalid_image")
        self.assertEqual(self.provider_calls, 0)

    def test_recognized_scene_description_shapes_match_the_manual_request(self):
        self.server.visual_diagnostics = True
        client = self.join()["clientId"]
        provider = self.server.visual.provider
        provider.clock = lambda: self.clock
        provider.settings = replace(provider.settings, max_requests=8)
        provider.transport = Mock(wraps=self.provider_reply)
        cases = (
            ("describe my surrounding", "surroundings_noun"),
            ("describe the surrounding area", "surroundings_noun"),
            ("describe what's around me", "surroundings_view"),
            ("what can you see around me", "surroundings_question"),
        )
        with self.assertLogs("server", level="WARNING") as logs:
            self.post("/api/visual-consent", {"enabled": True, "provider": "Gemini"}, client=client)
            button = self.visual_answer(client, extra={"X-Oraya-Question": quote(
                "Describe the surroundings in this image, including nearby objects and any visible text."
            )})
            self.assertEqual(button["status"], "answered")
            for phrase, shape in cases:
                with self.subTest(phrase=phrase):
                    self.clock += 60
                    spoken = self.visual_answer(client, extra={"X-Oraya-Question": quote(phrase)})
                    self.assertEqual(spoken["status"], "answered")
                    self.assertEqual(set(spoken), set(button))
                    self.assertEqual(spoken["answer"], button["answer"])
                    self.assertEqual(provider.transport.call_args.args[:3], provider.transport.call_args_list[0].args[:3])
                    self.assertIn(f"request_shape={shape}", logs.output[-1])
                    self.assertNotIn(phrase, logs.output[-1])

            for phrase, shape in (
                ("describe the surrounding area yesterday", "surroundings_unmatched"),
                ("describe what you see and identify the person", "description_unmatched"),
                ("where am i going", "question_unmatched"),
            ):
                with self.subTest(phrase=phrase):
                    rejected = self.visual_answer(client, extra={"X-Oraya-Question": quote(phrase)})
                    self.assertEqual(rejected["status"], "unsupported_request")
                    self.assertIn(f"request_shape={shape}", logs.output[-1])
                    self.assertIn("gemini=not_called", logs.output[-1])
                    self.assertNotIn(phrase, logs.output[-1])
        self.assertEqual(self.provider_calls, len(cases) + 1)

    def test_provider_config_diagnostics_distinguish_status_consent_and_expiry(self):
        self.server.visual_diagnostics = True
        client = self.join()["clientId"]
        with self.assertLogs("server", level="WARNING") as logs:
            config, _ = self.post("/api/visual-config", {}, client=client)
            self.assertTrue(config["configured"])
            self.assertFalse(config["consent"])
            self.post("/api/visual-consent", {"enabled": True, "provider": "Gemini"}, client=client)
            self.post("/api/visual-config", {}, client="expired-test-client", expected=410)
            self.server.hosted.settings = Settings()
            disabled, _ = self.post("/api/visual-config", {}, client=client)
            self.assertFalse(disabled["configured"])
        self.assertEqual(len(logs.output), 4)
        self.assertIn("endpoint=/api/visual-config", logs.output[0])
        self.assertIn("provider=Gemini configured=true consent=false", logs.output[0])
        self.assertIn("endpoint=/api/visual-consent", logs.output[1])
        self.assertIn("provider=Gemini configured=true consent=true", logs.output[1])
        self.assertIn("HTTP 410 outcome=phone_session", logs.output[2])
        self.assertIn("provider=Gemini configured=false consent=false", logs.output[3])
        self.assertNotIn(client, "\n".join(logs.output))

    def test_visual_diagnostics_report_outcome_codes_only(self):
        self.server.visual_diagnostics = True
        client = self.join()["clientId"]
        provider = self.server.visual.provider
        provider.clock = lambda: self.clock
        with self.assertLogs("server", level="WARNING") as logs:
            self.visual_answer("expired-test-client", expected=410)
            self.visual_answer(client, expected=403)
            self.post("/api/visual-consent", {"enabled": True, "provider": "Gemini"}, client=client)
            self.post("/api/visual-answer", b"", client=client, expected=413)
            self.visual_answer(client, extra={"X-Oraya-Question": quote("private fixture question")})
            self.visual_answer(client)
            self.clock += 60
            provider.transport = Mock(return_value=(200, b"invalid provider JSON"))
            self.visual_answer(client, expected=502)

        messages = [record.getMessage() for record in logs.records if "endpoint=/api/visual-answer" in record.getMessage()]
        expected = [
            (410, "phone_session", "denied", "not_checked", "not_read", "not_checked", "not_called"),
            (403, "consent_required", "authorized", "denied", "not_read", "not_checked", "not_called"),
            (413, "upload_limit", "authorized", "allowed", "not_read", "not_checked", "not_called"),
            (200, "unsupported_request", "authorized", "allowed", "received", "passed", "not_called"),
            (200, "answered", "authorized", "allowed", "received", "passed", "answered"),
            (502, "provider_malformed", "authorized", "allowed", "received", "passed", "provider_malformed"),
        ]
        self.assertEqual(len(messages), len(expected))
        for message, (status, outcome, session, hosted, received, validation, gemini) in zip(messages, expected):
            self.assertRegex(message, rf"^Oraya visual response HTTP {status} outcome={outcome} endpoint=/api/visual-answer request_id=[a-f0-9-]+ observation=(?:[a-f0-9-]+|none) ")
            self.assertIn(f"session={session} hosted={hosted} image={received} validation={validation}", message)
            self.assertTrue(message.endswith(f"gemini={gemini} persistence=not_requested"))
        for private in ("private fixture question", "Saved local text", "invalid provider JSON", "oraya-native-test-token", client):
            self.assertNotIn(private, "\n".join(messages))

    def test_surroundings_requires_explicit_save_and_is_retrievable(self):
        client = self.join()["clientId"]
        _, response_headers = self.post("/api/memory/recover", {}, client=client)
        cookie = response_headers["Set-Cookie"].split(";", 1)[0]
        consent, _ = self.post("/api/memory/control", {"enabled": True}, client=client, cookie=cookie)
        self.post("/api/visual-consent", {"enabled": True, "provider": "Gemini"}, client=client)
        self.server.visual_diagnostics = True
        retrieve = {"mode": "last", "keyword": "", "start": None, "end": None, "anchor": None, "cursor": None}
        with self.assertLogs("server", level="WARNING") as logs:
            answer = self.visual_answer(client, cookie=cookie, extra={"X-Oraya-Question": "describe%20surroundings"})
            before, _ = self.post("/api/memory/retrieve", retrieve, client=client, cookie=cookie)
            self.assertEqual(before["status"], "no_history")
            ref = answer["capture_reference"]
            generation = consent["generation"]
            upload, _ = self.post("/api/read-text", image(), client=client, cookie=cookie, extra={
                "X-Oraya-Request": ref["request_id"], "X-Oraya-Captured-At": ref["captured_at"],
                "X-Oraya-Memory-Generation": str(generation),
            })
            self.assertEqual(upload["memory"]["status"], "ready")
            save = {"observation": ref["request_id"], "generation": generation}
            with patch.object(self.server.memory.store, "write_visual", side_effect=OSError("test visual update failure")):
                self.post("/api/memory/save", save, client=client, cookie=cookie, expected=503)
            rolled_back, _ = self.post("/api/memory/retrieve", retrieve, client=client, cookie=cookie)
            self.assertEqual(rolled_back["status"], "no_history")
            self.assertEqual(list(self.server.memory.store.root.glob("*/*.png")), [])
            self.assertEqual(self.post("/api/memory/save", save, client=client, cookie=cookie)[0]["status"], "saved")
            committed, _ = self.post("/api/memory/observation", {"observation": ref["request_id"]}, client=client, cookie=cookie)
            self.assertEqual(committed["entry"]["scene_description"], answer["answer"])
            self.assertEqual(committed["entry"]["visual_objects"], answer["visual_observations"])
            visual = {**save, "scene_description": answer["answer"], "visual_objects": answer["visual_observations"]}
            self.assertTrue(self.post("/api/memory/visual", visual, client=client, cookie=cookie)[0]["retry"])
        entries, _ = self.post("/api/memory/retrieve", retrieve, client=client, cookie=cookie)
        self.assertEqual(len(entries["entries"]), 1)
        entry = entries["entries"][0]
        self.assertEqual(entry["observation_identity"], ref["request_id"])
        self.assertEqual(entry["browser_capture_at_utc"], ref["captured_at"])
        self.assertEqual(entry["scene_description"], answer["answer"])
        self.assertEqual(entry["visual_objects"], answer["visual_observations"])
        for term in ("red circle", "cup"):
            matches, _ = self.post("/api/memory/retrieve", {**retrieve, "mode": "search", "keyword": term}, client=client, cookie=cookie)
            self.assertEqual([row["observation_identity"] for row in matches["entries"]], [ref["request_id"]])
        managed_images = list(self.server.memory.store.root.glob("*/*.png"))
        self.assertEqual(len(managed_images), 1)
        self.assertEqual(managed_images[0].parent.name, consent["session_identity"])
        self.assertEqual(managed_images[0].read_bytes(), image())
        self.assertEqual([record.getMessage().rsplit("persistence=", 1)[-1] for record in logs.records], [
            "not_requested", "staged", "save_failed", "saved", "already_saved",
        ])

        browser = {"Origin": self.base}
        viewer = self.post("/api/join", {"role": "viewer"}, extra=browser)[0]["clientId"]
        snapshot = self.server.dashboard.snapshot(viewer)
        frame = {"revision": snapshot["revision"], "observation": ref["request_id"], "kind": "full"}
        self.post("/api/dashboard/image", frame, client=viewer, extra=browser, expected=403)
        approval = {"viewer_reference": snapshot["viewer_reference"], "history": True, "activity": False}
        self.post("/api/dashboard/control", approval, client=client, expected=403)
        grant, _ = self.post("/api/dashboard/control", approval, client=client, cookie=cookie)
        frame["revision"] = grant["revision"]
        history, _ = self.post("/api/dashboard/history", {
            "revision": grant["revision"], "keyword": "cup", "start": entry["server_received_at_utc"],
            "end": entry["server_received_at_utc"], "anchor": None, "cursor": None,
        }, client=viewer, extra=browser)
        self.assertEqual(history["entries"][0]["scene_description"], answer["answer"])
        self.assertTrue(history["entries"][0]["thumbnail_available"])
        original, headers = self.post("/api/dashboard/image", frame, client=viewer, extra=browser)
        self.assertEqual(headers.get_content_type(), "image/png")
        self.assertEqual(original, image())
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.post("/api/dashboard/control", {**approval, "history": False}, client=client, cookie=cookie)
        self.post("/api/dashboard/image", frame, client=viewer, extra=browser, expected=403)

    def test_optional_ocr_timeout_leaves_time_for_native_visual_answer(self):
        client = self.join()["clientId"]
        self.post("/api/visual-consent", {"enabled": True, "provider": "Gemini"}, client=client)
        actual_clock = time.monotonic
        elapsed = 0

        def clock():
            return actual_clock() + elapsed

        def ocr_timeout(read, mime, deadline):
            nonlocal elapsed
            read()
            elapsed += max(0, deadline - clock())
            raise LiveOCRError(504, "timeout", "Test OCR deadline elapsed.")

        self.server.ocr.execute.side_effect = ocr_timeout
        with patch.object(time, "monotonic", clock):
            answer = self.visual_answer(client, extra={"X-Oraya-Question": "describe%20surroundings"})
        self.assertEqual(answer["status"], "answered")
        self.assertEqual(self.provider_calls, 1)

    def test_manual_and_voice_requests_share_the_gemini_rate_limit(self):
        client = self.join()["clientId"]
        self.post("/api/visual-consent", {"enabled": True, "provider": "Gemini"}, client=client)
        self.server.visual.provider.clock = lambda: self.clock
        button = {"X-Oraya-Question": quote("Describe the surroundings in this image, including nearby objects and any visible text.")}
        voice = {"X-Oraya-Question": "describe%20surroundings"}
        self.assertEqual(self.visual_answer(client, extra=button)["status"], "answered")
        self.assertEqual(self.visual_answer(client, extra=voice, expected=429)["error"]["code"], "local_rate_limit")
        self.assertEqual(self.provider_calls, 1)
        self.clock += 60
        self.assertEqual(self.visual_answer(client, extra=voice)["status"], "answered")
        self.assertEqual(self.provider_calls, 2)

    def test_idle_native_requests_and_slow_answer_survive_browser_lease(self):
        client = self.join()["clientId"]
        self.post("/api/visual-config", {}, client=client)
        _, headers = self.post("/api/memory/recover", {}, client=client)
        cookie = headers["Set-Cookie"].split(";", 1)[0]
        self.post("/api/memory/control", {"enabled": True}, client=client, cookie=cookie)
        self.clock = 9
        config, _ = self.post("/api/visual-config", {}, client=client)
        self.assertTrue(config["configured"])
        consent, _ = self.post("/api/visual-consent", {"enabled": True, "provider": "Gemini"}, client=client)
        answer, _ = self.post("/api/visual-answer", image(), client=client, extra={
            "X-Oraya-Captured-At": iso(now()), "X-Oraya-Request": str(uuid4()),
            "X-Oraya-Question": "What%20is%20in%20this%20image%3F",
            "X-Oraya-Hosted-Generation": str(consent["generation"]),
        })
        self.assertEqual(answer["status"], "answered")
        self.assertEqual(self.provider_calls, 1)
        self.post("/api/memory/retrieve", {
            "mode": "last", "keyword": "", "start": None, "end": None, "anchor": None, "cursor": None,
        }, client=client, cookie=cookie)
        self.clock += NATIVE_IDLE_SECONDS + 1
        with self.assertLogs("server", level="WARNING"):
            expired, _ = self.post("/api/visual-config", {}, client=client, expected=410)
        self.assertEqual(expired["error"]["code"], "phone_session")
        invalid, _ = self.post("/api/memory/recover", {}, client="unknown-client", expected=410)
        self.assertEqual(invalid["error"]["code"], "phone_session")

    def test_native_rejoin_revokes_old_id_and_requires_recovery_proof(self):
        client = self.join()["clientId"]
        _, headers = self.post("/api/memory/recover", {}, client=client)
        cookie = headers["Set-Cookie"].split(";", 1)[0]
        self.post("/api/memory/control", {"enabled": True}, client=client, cookie=cookie)
        self.post("/api/visual-consent", {"enabled": True, "provider": "Gemini"}, client=client)
        self.join(expected=409)
        self.join(cookie="__Host-OrayaMemory=wrong", expected=409)
        replacement = self.join(cookie)["clientId"]
        self.assertNotEqual(replacement, client)
        restored, _ = self.post("/api/memory/recover", {}, client=replacement, cookie=cookie)
        self.assertEqual(restored["status"], "restored")
        self.assertFalse(restored["enabled"])
        config, _ = self.post("/api/visual-config", {}, client=replacement)
        self.assertFalse(config["consent"])
        invalid, _ = self.post("/api/visual-config", {}, client=client, expected=410)
        self.assertEqual(invalid["error"]["code"], "phone_session")


if __name__ == "__main__":
    unittest.main()
