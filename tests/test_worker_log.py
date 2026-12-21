"""The log says why a phrase left no text, without any words in it."""
import time
import unittest
from types import SimpleNamespace
from unittest import mock

import numpy as np

from natterpad import worker
from natterpad.config import SAMPLE_RATE
from natterpad.transcriber import Review


class WorkerLogTest(unittest.TestCase):
    def finish(self, seconds, heard=""):
        """What is logged for a phrase whose key was let go a while ago."""
        samples = np.zeros(int(seconds * SAMPLE_RATE), dtype=np.float32)
        rec = SimpleNamespace(aborted=False, released=True, released_at=time.monotonic() - 1, text="", screen="",
                              samples=lambda: samples, stop=lambda: None)
        transcriber = SimpleNamespace(extend=lambda *_: ("", 0.0), review=lambda _samples: Review(heard, 1, 0))
        with self.assertLogs("natterpad.worker", "INFO") as logs:
            worker.log.info("begin")
            worker.stream_utterance(rec, mock.Mock(stale=lambda _rec: False), transcriber)
        return logs.output[1:]

    def test_says_when_nothing_was_heard(self):
        self.assertEqual(self.finish(2), ["INFO:natterpad.worker:no words were heard in 2.0s of sound, "
                                          "at 0% of full volume"])

    def test_says_when_the_key_was_only_tapped(self):
        self.assertEqual(self.finish(0.1), ["INFO:natterpad.worker:the talk key was let go too soon for a phrase"])

    def test_says_nothing_about_words(self):
        self.assertEqual(self.finish(2, "Something private."), [])


if __name__ == "__main__":
    unittest.main()
