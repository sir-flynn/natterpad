"""Records from a virtual cable named AU05. Set NATTERPAD_TEST_CABLE=1 when BlackHole is installed."""
import os
import sys
import time
import unittest

if sys.platform != "darwin" or not os.environ.get("NATTERPAD_TEST_CABLE"):
    raise unittest.SkipTest("needs a Mac and BlackHole")

import numpy as np
import sounddevice as sd

from tests.mac_desktop import create_au05
from natterpad.config import SAMPLE_RATE, TAIL_SECONDS
from natterpad.desktop.microphone import Microphone
from natterpad.macos.microphone import CORE_AUDIO


class MicrophoneTest(unittest.TestCase):
    def test_only_the_au05_is_recorded_even_when_plugged_in_late(self):
        microphone = Microphone(CORE_AUDIO)
        microphone.prepare()
        with self.assertLogs("natterpad.desktop.microphone", "WARNING"):
            self.assertIsNone(microphone.start_recording(), "other microphones are present and must not be used")
        create_au05()
        cable = next(device["index"] for device in sd.query_devices() if "BlackHole" in device["name"])
        tone = 0.5 * np.sin(2 * np.pi * 440 * np.arange(48000 * 6) / 48000).astype(np.float32)

        recording = microphone.start_recording()
        self.assertIsNotNone(recording)
        sd.play(np.column_stack([tone, tone]), 48000, device=cable)
        self.addCleanup(sd.stop)
        time.sleep(3)
        self.assertFalse(microphone.silent())
        recording.release()
        time.sleep(TAIL_SECONDS + 0.5)
        samples = recording.samples()
        time.sleep(0.5)
        self.assertEqual(len(recording.samples()), len(samples), "the microphone is closed")
        self.assertAlmostEqual(len(samples) / SAMPLE_RATE, 3.25, delta=0.5)
        middle = samples[SAMPLE_RATE * 3 // 2:SAMPLE_RATE * 5 // 2]
        self.assertEqual(int(np.abs(np.fft.rfft(middle)).argmax()), 440)

        again = microphone.start_recording()
        self.assertIsNotNone(again)
        again.abort()


if __name__ == "__main__":
    unittest.main()
