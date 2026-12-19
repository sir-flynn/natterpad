import time
import unittest

import numpy as np

from natterpad.config import TAIL_SECONDS
from natterpad.recording import Recording


class FakeSource:
    def __init__(self, feed):
        self.feed = feed
        self.closed = 0

    def close(self):
        self.closed += 1


class RecordingTest(unittest.TestCase):
    def setUp(self):
        self.rec = Recording(FakeSource)
        self.addCleanup(self.rec.stop)
        self.source = self.rec._source

    def test_samples_ignore_half_a_frame(self):
        self.source.feed(np.array([0, 16384, -32768], dtype=np.int16).tobytes() + b"\x01")
        self.assertEqual(self.rec.samples().tolist(), [0.0, 0.5, -1.0])

    def test_microphone_closes_soon_after_release(self):
        self.rec.release()
        time.sleep(TAIL_SECONDS + 0.2)
        self.assertEqual(self.source.closed, 1)
        self.rec.stop()
        self.assertEqual(self.source.closed, 1)
