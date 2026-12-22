"""The speech model leaves the GPU when it is idle, and returns for the next phrase."""
import queue
import threading
import time
import unittest
import weakref
from types import SimpleNamespace
from unittest import mock

import numpy as np

from natterpad import settings, worker
from natterpad.dictation import NotResponding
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


def phrase(released=False, confirm=False):
    return SimpleNamespace(aborted=False, released=released, released_at=time.monotonic(), text="", confirm=confirm,
                           cut_off=False, stop=lambda: None)


class GpuSleepTest(unittest.TestCase):
    def setUp(self):
        self.model = FakeModel()
        self.transcriber = Transcriber(SimpleNamespace(model=self.model))
        self.limit = 0.05
        self.on_fatal = mock.Mock()
        for name, value in (("_IDLE_LOOK", 0.01), ("_WAKE_SECONDS", 0.1), ("_WAKE_RETRY", 0.01),
                            ("gpu_sleep_seconds", lambda: self.limit), ("LiveCount", mock.Mock())):
            patcher = mock.patch.object(worker, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def start(self, jobs, sessions, on_done, on_room):
        threading.Thread(target=worker.dictation_worker, daemon=True,
                         args=(jobs, self.transcriber, sessions, self.on_fatal, on_done, on_room)).start()

    def wait_for(self, condition):
        deadline = time.monotonic() + 5
        while not condition():
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.005)

    def test_sleeps_when_idle_and_wakes_for_a_phrase(self):
        jobs, done, heard = queue.Queue(), threading.Event(), []
        with mock.patch.object(worker, "stream_utterance", lambda *_: heard.append(self.transcriber.awake)):
            self.start(jobs, mock.Mock(), done.set, self.fail)
            self.wait_for(lambda: not self.transcriber.awake)
            with self.assertLogs("natterpad.worker", "INFO") as logs:
                jobs.put(phrase(released=True))
                self.assertTrue(done.wait(5))
        self.assertIn("INFO:natterpad.worker:the speech model is awake", logs.output)
        self.assertEqual(heard, [True])
        self.wait_for(lambda: not self.transcriber.awake)

    def test_a_program_that_is_stuck_is_not_a_fault_of_the_model(self):
        jobs, sessions, done = queue.Queue(), mock.Mock(), threading.Semaphore(0)
        with mock.patch.object(worker, "stream_utterance", side_effect=NotResponding):
            with self.assertLogs("natterpad.worker", "WARNING") as logs:
                self.start(jobs, sessions, done.release, self.fail)
                for _ in range(worker.MAX_FAILURES + 1):
                    jobs.put(phrase(released=True))
                    self.assertTrue(done.acquire(timeout=5))
        self.on_fatal.assert_not_called()
        sessions.current.settle.assert_not_called()  # the rest is not typed
        self.assertEqual(sessions.current.lose_words.call_count, worker.MAX_FAILURES + 1)
        self.assertIn("did not respond", logs.output[0])

    def test_lets_go_of_a_phrase_once_it_is_done(self):
        jobs = queue.Queue()
        sessions = SimpleNamespace(current=SimpleNamespace(finish_job=lambda rec: None))
        with mock.patch.object(worker, "stream_utterance", lambda *_: None):
            self.start(jobs, sessions, lambda: None, self.fail)
            rec = phrase(released=True)
            rec.sound = np.zeros(1)
            kept = weakref.ref(rec.sound)
            jobs.put(rec)
            del rec
            self.wait_for(lambda: kept() is None)

    def test_stays_when_turned_off_or_on_the_cpu(self):
        jobs = queue.Queue()
        for self.limit, self.model.device in ((None, "cuda"), (0.01, "cpu")):
            threading.Timer(0.1, jobs.put, ("phrase",)).start()
            self.assertEqual(worker._next_phrase(jobs, self.transcriber), "phrase")
            self.assertTrue(self.transcriber.awake)

    def test_waits_for_room_as_long_as_the_user_speaks(self):
        self.transcriber.sleep()
        self.model.failures = 10_000
        rec = phrase()
        told = []
        waiting = threading.Thread(target=worker._wake, args=(rec, self.transcriber, told.append), daemon=True)
        waiting.start()
        time.sleep(3 * worker._WAKE_SECONDS)
        self.assertTrue(waiting.is_alive())
        self.assertEqual(told, [worker.NO_ROOM], "while there is still time to stop")
        self.model.failures = 0
        waiting.join(5)
        self.assertEqual(told, [worker.NO_ROOM, None], "the notice is taken back")
        self.assertTrue(self.transcriber.awake)

    def test_a_full_gpu_is_explained_and_never_restarts_the_app(self):
        self.transcriber.sleep()
        self.model.failures = 10_000
        jobs, told, sessions = queue.Queue(), queue.Queue(), mock.Mock()
        session = sessions.current
        phrases = [phrase(released=True, confirm=True) for _ in range(worker.MAX_FAILURES + 1)]
        with self.assertLogs("natterpad.worker", "WARNING"):
            self.start(jobs, sessions, mock.Mock(), told.put)
            for rec in phrases:
                jobs.put(rec)
                self.assertEqual(told.get(timeout=5), worker.NO_ROOM)
                session.lose_words.assert_called_with(rec)
        self.on_fatal.assert_not_called()

    def test_running_out_while_transcribing_is_the_same(self):
        rec, jobs, told = phrase(released=True, confirm=True), queue.Queue(), queue.Queue()
        rec.text = "send this unfinished"
        full = mock.Mock(side_effect=RuntimeError("CUDA failed with error out of memory"))
        with mock.patch.object(worker, "stream_utterance", full), self.assertLogs("natterpad.worker", "WARNING"):
            self.start(jobs, mock.Mock(), mock.Mock(), told.put)
            for _ in range(worker.MAX_FAILURES + 1):
                jobs.put(rec)
                self.assertEqual(told.get(timeout=5), worker.NO_ROOM)
        self.on_fatal.assert_not_called()
        self.assertFalse(self.transcriber.awake)

    def test_any_other_failure_still_restarts_the_app(self):
        self.transcriber.sleep()
        self.model.load_model = mock.Mock(side_effect=RuntimeError("CUDA failed with error unknown error"))
        jobs, ended = queue.Queue(), threading.Event()
        self.on_fatal.side_effect = ended.set
        with self.assertLogs("natterpad.worker", "ERROR"):
            self.start(jobs, mock.Mock(), mock.Mock(), mock.Mock())
            for _ in range(worker.MAX_FAILURES):
                jobs.put(phrase(released=True))
            self.assertTrue(ended.wait(5))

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
