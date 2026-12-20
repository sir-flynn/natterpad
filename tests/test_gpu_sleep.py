"""The speech model leaves the GPU when it is idle, and returns for the next phrase."""
import queue
import threading
import time
import unittest
from types import SimpleNamespace
from unittest import mock

from natterpad import settings, worker
from natterpad.transcriber import Transcriber


class FakeModel:
    """Stands in for CTranslate2's model."""

    def __init__(self, device="cuda"):
        self.device = device
        self.model_is_loaded = True
        self.failures = 0

    def unload_model(self, to_cpu):
        assert to_cpu
        self.model_is_loaded = False

    def load_model(self):
        if self.failures:
            self.failures -= 1
            raise RuntimeError("CUDA failed with error out of memory")
        self.model_is_loaded = True


class GpuSleepTest(unittest.TestCase):
    def setUp(self):
        self.model = FakeModel()
        self.transcriber = Transcriber(SimpleNamespace(model=self.model))
        self.limit = 0.05
        for name, value in (("_IDLE_LOOK", 0.01), ("_WAKE_SECONDS", 0.1), ("_WAKE_RETRY", 0.01),
                            ("gpu_sleep_seconds", lambda: self.limit)):
            patcher = mock.patch.object(worker, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def wait_for(self, condition):
        deadline = time.monotonic() + 5
        while not condition():
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.005)

    def test_sleeps_when_idle_and_wakes_for_a_phrase(self):
        jobs, done, heard = queue.Queue(), threading.Event(), []
        with mock.patch.object(worker, "stream_utterance", lambda *_: heard.append(self.transcriber.awake)):
            threading.Thread(target=worker.dictation_worker, daemon=True,
                             args=(jobs, self.transcriber, mock.Mock(), self.fail, done.set, self.fail)).start()
            self.wait_for(lambda: not self.transcriber.awake)
            jobs.put(mock.Mock())
            self.assertTrue(done.wait(5))
        self.assertEqual(heard, [True])
        self.wait_for(lambda: not self.transcriber.awake)

    def test_stays_when_turned_off_or_on_the_cpu(self):
        jobs = queue.Queue()
        for self.limit, self.model.device in ((None, "cuda"), (0.01, "cpu")):
            threading.Timer(0.1, jobs.put, ("phrase",)).start()
            self.assertEqual(worker._next_phrase(jobs, self.transcriber), "phrase")
            self.assertTrue(self.transcriber.awake)

    def test_waits_a_moment_for_room_on_the_gpu(self):
        self.transcriber.sleep()
        self.model.failures = 2
        worker._wake(self.transcriber)
        self.assertTrue(self.transcriber.awake)

    def test_says_so_when_there_is_no_room(self):
        self.transcriber.sleep()
        self.model.failures = 10_000
        jobs, told = queue.Queue(), queue.Queue()
        jobs.put(mock.Mock())
        with self.assertLogs("natterpad.worker", "ERROR"):
            threading.Thread(target=worker.dictation_worker, daemon=True,
                             args=(jobs, self.transcriber, mock.Mock(), self.fail, lambda: None, told.put)).start()
            self.assertEqual(told.get(timeout=5), worker.NO_ROOM)

    def test_the_setting(self):
        parse = settings.SETTINGS["gpu-sleep"].parse
        self.assertEqual([parse(value) for value in ("5", "OFF", "1440")], ["5", "off", "1440"])
        for value in ("0", "-1", "1441", "1.5", "soon", "²"):
            self.assertRaises(ValueError, parse, value)
        for value, seconds in (("2", 120.0), ("off", None)):
            with mock.patch.dict("os.environ", NATTERPAD_GPU_SLEEP=value):
                self.assertEqual(settings.gpu_sleep_seconds(), seconds)


if __name__ == "__main__":
    unittest.main()
