"""Records from a virtual cable. Set NATTERPAD_TEST_CABLE=1 when VB-CABLE is installed."""
import os
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

if sys.platform != "win32" or not os.environ.get("NATTERPAD_TEST_CABLE"):
    raise unittest.SkipTest("needs Windows and VB-CABLE")

import numpy as np
import sounddevice as sd

from natterpad.config import SAMPLE_RATE, TAIL_SECONDS
from natterpad.desktop.microphone import Microphone
from natterpad.windows.microphone import WASAPI


class MicrophoneTest(unittest.TestCase):
    def play_tone(self):
        api = next(index for index, api in enumerate(sd.query_hostapis()) if api["name"] == "Windows WASAPI")
        device = next(item for item in sd.query_devices()
                      if item["hostapi"] == api and item["name"].startswith("Speakers"))
        rate = int(device["default_samplerate"])
        tone = 0.5 * np.sin(2 * np.pi * 440 * np.arange(rate * 4) / rate)
        sd.play(np.column_stack([tone, tone]).astype(np.float32), rate, device=device["index"])
        self.addCleanup(sd.stop)

    def test_records_16_khz_and_closes_after_release(self):
        self.play_tone()
        microphone = Microphone(WASAPI, "CABLE Output")
        recording = microphone.start_recording()
        self.assertIsNotNone(recording)
        time.sleep(2)
        self.assertFalse(microphone.silent())
        recording.release()
        time.sleep(TAIL_SECONDS + 0.5)
        samples = recording.samples()
        time.sleep(0.5)
        self.assertEqual(len(recording.samples()), len(samples))
        self.assertAlmostEqual(len(samples) / SAMPLE_RATE, 2.25, delta=0.5)
        middle = samples[SAMPLE_RATE // 2:SAMPLE_RATE * 3 // 2]
        self.assertAlmostEqual(int(np.abs(np.fft.rfft(middle)).argmax()), 440, delta=2)  # a busy machine may skip a bit

    def test_records_on_another_thread(self):
        """As in the app, where the keys are handled away from the main thread."""
        microphone = Microphone(WASAPI, "CABLE Output")

        def record():
            microphone.prepare()
            return microphone.start_recording()

        with ThreadPoolExecutor() as pool, self.assertNoLogs("natterpad.desktop.microphone", "WARNING"):
            recording = pool.submit(record).result(timeout=20)
        time.sleep(1)
        recording.abort()
        self.assertGreater(len(recording.samples()), SAMPLE_RATE // 2)

    def test_missing_microphone_is_not_replaced(self):
        with self.assertLogs("natterpad.desktop.microphone", "WARNING"):
            self.assertIsNone(Microphone(WASAPI, "No such device").start_recording())

    def test_records_again_after_devices_are_listed_again(self):
        microphone = Microphone(WASAPI, "CABLE Output")
        first = microphone.start_recording()
        microphone._refresh()
        first.abort()
        second = microphone.start_recording()
        self.assertIsNotNone(second)
        second.abort()
