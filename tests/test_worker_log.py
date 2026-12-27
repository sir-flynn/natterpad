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
    def finish(self, seconds, heard="", held=0.2, cuts=(), habits=None):
        """What is logged for a phrase whose key was let go a while ago."""
        samples = np.zeros(int(seconds * SAMPLE_RATE), dtype=np.float32)
        released = time.monotonic() - 1
        rec = SimpleNamespace(aborted=False, released=True, pressed_at=released - held, released_at=released,
                              text="", screen="", keypad=True, cuts=cuts, samples=lambda: samples, stop=lambda: None)
        transcriber = SimpleNamespace(extend=lambda *_: ("", 0.0), review=lambda _samples, _keypad: Review(heard, 1, 0))
        with self.assertLogs("natterpad.worker", "INFO") as logs:
            worker.log.info("begin")
            worker.stream_utterance(rec, mock.Mock(stale=lambda _rec: False), transcriber, mock.Mock(),
                                    lambda _text, _timing: None, habits or mock.Mock())
        return logs.output[1:]

    def test_a_phrase_with_cancelled_words_is_no_habit(self):
        for cuts, count in (([], 1), ([(0, "lovely")], 0)):
            habits = mock.Mock()
            self.finish(2, "Lovely", cuts=cuts, habits=habits)
            self.assertEqual(habits.notice.call_count, count)

    def test_says_when_nothing_was_heard(self):
        self.assertEqual(self.finish(2), ["INFO:natterpad.worker:no words were heard in 2.0s of sound, "
                                          "at 0% of full volume"])

    def test_says_when_the_key_was_only_tapped(self):
        self.assertEqual(self.finish(0.1), ["INFO:natterpad.worker:the talk key was let go too soon for a phrase"])

    def test_says_when_the_microphone_sent_too_little(self):
        self.assertEqual(self.finish(0.1, held=15), ["WARNING:natterpad.worker:the key was held for 15.0s, "
                                                     "but the microphone sent only 0.1s of sound"])

    def test_says_how_long_the_words_took_but_not_which(self):
        self.assertEqual(self.finish(2, "Something private."), [
            "INFO:natterpad.worker:2.0s of sound; its words were ready 1.0s after the key was let go"])


if __name__ == "__main__":
    unittest.main()
