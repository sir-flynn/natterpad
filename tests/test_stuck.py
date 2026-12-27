"""What happens when Whisper gets stuck on a few words."""
import unittest
from types import SimpleNamespace
from unittest import mock

import numpy as np

from natterpad.cleanup import is_stuck
from natterpad.config import SAMPLE_RATE
from natterpad.transcriber import Review, Transcriber

_STUCK = "I talk to" + " multiple sessions" * 6


class StuckTest(unittest.TestCase):
    def test_words_that_come_again_and_again(self):
        for text in ("I talk to many agents" + " and multiple sessions" * 4 + ". A mental overload.",
                     "Sessions, sessions. " * 4, "Hello, " * 8, "So " + "I think the biggest advantage is that " * 4):
            self.assertTrue(is_stuck(text), text)

    def test_what_people_do_say(self):
        for text in ("", "No, no, no, no, no.", "Hahahahahahaha.", "Again and again and again.",
                     "We have multiple agents and multiple sessions and multiple projects and multiple windows.",
                     "Knock knock. Knock knock. Knock knock."):
            self.assertFalse(is_stuck(text), text)

    def review(self, *heard):
        """What becomes of it when Whisper hears these, one after another."""
        def words(text):
            return [SimpleNamespace(words=[SimpleNamespace(start=number / 2, end=number / 2 + 0.4, word=f" {word}")
                                           for number, word in enumerate(text.split())])], None
        model = mock.Mock(hf_tokenizer=SimpleNamespace(token_to_id=lambda _token: None))
        model.transcribe.side_effect = map(words, heard)
        self.voice = mock.Mock(mark=mock.Mock(side_effect=lambda _sentence, mark, *_: mark))
        review = Transcriber(model, self.voice).review(np.zeros(SAMPLE_RATE, dtype=np.float32))
        self.assertEqual(model.transcribe.call_count, len(heard))
        return review

    def test_a_phrase_is_heard_once_unless_it_got_stuck(self):
        self.assertEqual(self.review("I talk to multiple sessions").text, "I talk to multiple sessions.")
        self.assertEqual(self.review(_STUCK, "I talk to you").text, "I talk to you.")

    def test_the_live_words_are_kept_if_it_stays_stuck(self):
        with self.assertLogs("natterpad.transcriber", "WARNING") as logs:
            self.assertEqual(self.review(_STUCK, _STUCK), Review("", 0, 0))
        self.assertNotIn("sessions", logs.output[0])
        self.voice.mark.assert_not_called()  # it would learn from it how the user talks


if __name__ == "__main__":
    unittest.main()
