"""Offline room tests: no camera, certificate trust changes, or database access."""
import unittest
import socket
from types import SimpleNamespace
from server import NATIVE_IDLE_SECONDS, Room, SignalError, LocalServer, Handler


class PortBindingTests(unittest.TestCase):
    def test_second_server_cannot_share_existing_port(self):
        with LocalServer(("127.0.0.1", 0), Handler) as first:
            with self.assertRaises(OSError):
                LocalServer(first.server_address, Handler)

    def test_reuseaddr_listener_cannot_share_exclusively_bound_port(self):
        with LocalServer(("127.0.0.1", 0), Handler) as first:
            with socket.socket() as competing:
                competing.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                with self.assertRaises(OSError):
                    competing.bind(first.server_address)


class RoomTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.room = Room(lambda: self.now)

    def test_either_role_can_arrive_first(self):
        for first, second in (("phone", "viewer"), ("viewer", "phone")):
            room = Room()
            a = room.join(first)["clientId"]
            self.assertEqual(room.events(a)["events"], [])
            b = room.join(second)["clientId"]
            self.assertEqual(room.events(a)["events"], [{"type": "peer-ready"}])
            self.assertEqual(room.events(b)["events"], [{"type": "peer-ready"}])

    def test_single_client_per_role(self):
        self.room.join("phone")
        with self.assertRaises(SignalError) as error:
            self.room.join("phone")
        self.assertEqual(error.exception.status, 409)

    def test_messages_ordered_and_drained(self):
        phone = self.room.join("phone")["clientId"]
        viewer = self.room.join("viewer")["clientId"]
        self.room.events(viewer)
        messages = [{"type": "offer", "session": "a"}, {"type": "candidate", "session": "a"}]
        for message in messages:
            self.room.send(phone, message)
        self.assertEqual(self.room.events(viewer)["events"], messages)
        self.assertEqual(self.room.events(viewer)["events"], [])

    def test_stop_and_restart_are_not_deduplicated(self):
        phone = self.room.join("phone")["clientId"]
        viewer = self.room.join("viewer")["clientId"]
        self.room.events(viewer)
        for message in ({"type": "camera-stopped"}, {"type": "offer", "session": "new"}):
            self.room.send(phone, message)
        self.assertEqual([e["type"] for e in self.room.events(viewer)["events"]], ["camera-stopped", "offer"])

    def test_expiry_announced_once(self):
        phone = self.room.join("phone")["clientId"]
        viewer = self.room.join("viewer")["clientId"]
        self.room.events(viewer)
        self.now = 5
        self.room.events(viewer)
        self.now = 9
        self.assertEqual(self.room.events(viewer)["events"], [{"type": "peer-left"}])
        self.assertEqual(self.room.events(viewer)["events"], [])
        with self.assertRaises(SignalError):
            self.room.events(phone)
        self.room.join("phone")

    def test_role_cannot_impersonate_other_role(self):
        phone = self.room.join("phone")["clientId"]
        with self.assertRaises(SignalError):
            self.room.send(phone, {"type": "frame-received"})

    def test_native_phone_is_not_expired_by_browser_lease_or_queued_browser_events(self):
        phone = self.room.join("phone", native=True)["clientId"]
        viewer = self.room.join("viewer")["clientId"]
        self.room.send(viewer, {"type": "candidate"})
        self.assertEqual(self.room.clients["phone"]["events"], [])
        self.now = 9
        self.room.authorize_phone(phone)
        self.assertNotIn("viewer", self.room.clients)
        self.now += NATIVE_IDLE_SECONDS
        self.room.authorize_phone(phone)
        self.now += NATIVE_IDLE_SECONDS + 1
        with self.assertLogs("server", level="WARNING") as logs:
            with self.assertRaises(SignalError) as error:
                self.room.authorize_phone(phone)
        self.assertEqual(error.exception.status, 410)
        self.assertIn("idle", logs.output[0])
        self.assertNotIn(phone, logs.output[0])

    def test_replacing_native_phone_requires_its_bound_recovery_credential(self):
        phone = self.room.join("phone", native=True)["clientId"]
        self.room.bind_native_recovery(phone, "test-private-recovery-cookie")
        for options in ({}, {"native": True}, {"native": True, "recovery_cookie": "wrong"}):
            with self.assertRaises(SignalError) as error:
                self.room.join("phone", **options)
            self.assertEqual(error.exception.status, 409)
        self.room.authorize_phone(phone)
        replacement = self.room.join("phone", native=True, recovery_cookie="test-private-recovery-cookie")["clientId"]
        self.assertNotEqual(phone, replacement)
        with self.assertRaises(SignalError) as error:
            self.room.authorize_phone(phone)
        self.assertEqual(error.exception.status, 410)
        self.room.authorize_phone(replacement)

    def test_phone_session_survives_viewer_disconnect_and_reconnection(self):
        phone = self.room.join("phone")["clientId"]
        viewer = self.room.join("viewer")["clientId"]
        self.room.events(phone)
        self.room.remove("viewer")
        self.assertEqual(self.room.events(phone)["events"], [{"type": "peer-left"}])
        self.room.authorize_phone(phone)
        replacement = self.room.join("viewer")["clientId"]
        self.assertNotEqual(viewer, replacement)
        self.assertEqual(self.room.events(phone)["events"], [{"type": "peer-ready"}])
        self.room.authorize_phone(phone)


class NativeRequestTests(unittest.TestCase):
    def request(self, headers):
        return SimpleNamespace(
            client_address=("192.168.1.25", 40000),
            headers=headers,
            server=SimpleNamespace(allowed_hosts={"192.168.1.2:8443"}),
        )

    def test_native_requests_without_browser_origin_require_native_marker(self):
        native = self.request({"Host": "192.168.1.2:8443", "X-Oraya-Native": "react-native"})
        Handler.check_request(native, post=True)
        unmarked = self.request({"Host": "192.168.1.2:8443"})
        with self.assertRaises(SignalError) as error:
            Handler.check_request(unmarked, post=True)
        self.assertEqual(error.exception.status, 403)

    def test_native_marker_does_not_bypass_foreign_browser_origin(self):
        foreign = self.request({"Host": "192.168.1.2:8443", "Origin": "https://attacker.invalid", "X-Oraya-Native": "react-native"})
        with self.assertRaises(SignalError) as error:
            Handler.check_request(foreign, post=True)
        self.assertEqual(error.exception.status, 403)

    def test_browser_same_origin_requests_remain_supported(self):
        browser = self.request({"Host": "192.168.1.2:8443", "Origin": "https://192.168.1.2:8443"})
        Handler.check_request(browser, post=True)

    def test_native_marker_does_not_replace_room_token_authentication(self):
        native = self.request({"Authorization": "Bearer wrong", "X-Oraya-Native": "react-native"})
        native.server.room_token = "private-room-token"
        with self.assertRaises(SignalError) as error:
            Handler.authenticate(native)
        self.assertEqual(error.exception.status, 403)


if __name__ == "__main__":
    unittest.main()
