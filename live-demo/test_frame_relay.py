import unittest
from uuid import uuid4

from server import Room, SignalError


class FrameRelayTest(unittest.TestCase):
    def setUp(self):
        self.time = 100.0
        self.room = Room(clock=lambda: self.time)
        self.phone = self.room.join("phone", native=True)["clientId"]
        self.viewer = self.room.join("viewer")["clientId"]
        self.share = str(uuid4())

    def start(self):
        return self.room.send(self.phone, {"type": "camera-started", "shareId": self.share,
                                           "transport": "jpeg"}, confirmed_native=True)

    def frame(self, sequence, data=b"jpeg-fixture"):
        return self.room.save_frame(self.phone, self.share, sequence, 100000, data)

    def assert_status(self, status, action):
        with self.assertRaises(SignalError) as failure:
            action()
        self.assertEqual(failure.exception.status, status)

    def test_latest_only_rate_limit_and_idle_expiration_preserve_sequence(self):
        self.assert_status(409, lambda: self.frame(1))
        self.assertEqual(self.start()["transport"], "jpeg")
        self.assertEqual(self.room.events(self.viewer)["frameStream"], self.share)
        self.assertTrue(self.frame(1)["accepted"])
        self.assert_status(429, lambda: self.frame(2))
        self.time += 0.13
        self.frame(3, b"newer")
        latest, age = self.room.viewer_frame(self.viewer, self.share, 1)
        self.assertEqual((latest["sequence"], latest["jpeg"], age), (3, b"newer", 0))
        self.assertIsNone(self.room.viewer_frame(self.viewer, self.share, 3))
        self.time += 3.1
        self.room.discard_idle_frame()
        self.assertNotIn("latest_frame", self.room.clients["phone"])
        self.assert_status(409, lambda: self.frame(2))
        self.assertTrue(self.frame(4)["accepted"])

    def test_viewer_departure_and_share_replacement_discard_frame(self):
        self.start()
        self.frame(1)
        old = self.share
        self.share = str(uuid4())
        self.start()
        self.assertIsNone(self.room.viewer_frame(self.viewer, self.share, 0))
        self.assert_status(409, lambda: self.room.save_frame(self.phone, old, 2, 100000, b"old"))
        self.frame(1)
        self.room.leave(self.viewer)
        self.assertNotIn("latest_frame", self.room.clients["phone"])
        self.assert_status(409, lambda: self.frame(2))
