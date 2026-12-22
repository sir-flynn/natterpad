"""What happens when Whisper gets stuck on a few words."""
import unittest
from types import SimpleNamespace
from unittest import mock

import numpy as np

from natterpad.cleanup import is_stuck
from natterpad.config import SAMPLE_RATE
from natterpad.transcriber import Review, Transcriber


class StuckTest(unittest.TestCase):
    def test_words_that_come_again_and_again(self):
        for text in ("I talk to many agents" + " and multiple sessions" * 4 + ". A mental overload.",
                     "Sessions, sessions. " * 4, "So " + "I think the biggest advantage is that " * 4):
            self.assertTrue(is_stuck(text), text)

    def test_what_people_do_say(self):
        for text in ("", "No, no, no, no, no.", "Hahahahahahaha.", "Again and again and again.",
                     "We have multiple agents and multiple sessions and multiple projects and multiple windows.",
                     "Knock knock. Knock knock. Knock knock."):
            self.assertFalse(is_stuck(text), text)

    def review(self, text):
        words = [SimpleNamespace(start=number / 2, end=number / 2 + 0.4, word=f" {word}")
                 for number, word in enumerate(text.split())]
        model = mock.Mock(transcribe=lambda *_, **__: ([SimpleNamespace(words=words)], None),
                          hf_tokenizer=SimpleNamespace(token_to_id=lambda _token: None))
        return Transcriber(model, mock.Mock(mark=lambda _sentence, mark, *_: mark)).review(
            np.zeros(SAMPLE_RATE, dtype=np.float32))

    def test_the_live_words_are_kept_then(self):
        with self.assertLogs("natterpad.transcriber", "WARNING") as logs:
            self.assertEqual(self.review("I talk to" + " multiple sessions" * 6), Review("", 0, 0))
        self.assertNotIn("sessions", logs.output[0])
        self.assertEqual(self.review("I talk to multiple sessions").text, "I talk to multiple sessions.")


if __name__ == "__main__":
    unittest.main()
