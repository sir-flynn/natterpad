import tempfile
import unittest
import warnings
from pathlib import Path

import numpy as np

from natterpad.tone import Voice, measure
from natterpad.transcriber import phrase_from_words

_RATE = 16000


def voice(*tones, loudness=0.1):
    """A buzz that passes through these semitones above 100 Hz, for 1.5 seconds."""
    count = int(1.5 * _RATE)
    semitones = np.interp(np.linspace(0, 1, count), np.linspace(0, 1, len(tones)), tones)
    phase = 2 * np.pi * np.cumsum(100 * 2 ** (semitones / 12)) / _RATE
    buzz = sum(np.sin(number * phase) / number for number in range(1, 6))
    return (loudness * buzz).astype(np.float32)


_FLAT = voice(2, 1, 0, -2)
_RISING = voice(1, 0, 0, 0, 7)
_EXCITED = voice(6, 9, 8, 2, loudness=0.2)


class ToneTest(unittest.TestCase):
    def setUp(self):
        warnings.simplefilter("error")
        self.addCleanup(warnings.resetwarnings)
        self.voice = Voice()

    def mark(self, sentence, mark, speech):
        return self.voice.mark(sentence, mark, speech, _RATE)

    def get_used_to_it(self):
        for _ in range(6):
            self.mark("It is done now", ".", _FLAT)

    def test_measures_pitch(self):
        self.assertAlmostEqual(measure(voice(12, 12), _RATE).height, 12, delta=0.3)
        self.assertGreater(measure(_RISING, _RATE).rise, 3)
        self.assertLess(measure(_FLAT, _RATE).rise, 0)

    def test_silence_and_noise_have_no_tone(self):
        noise = np.random.default_rng(1).normal(0, 0.05, _RATE).astype(np.float32)
        for speech in (np.zeros(0, np.float32), np.zeros(100, np.float32), np.zeros(_RATE, np.float32), noise):
            self.assertIsNone(measure(speech, _RATE))
            self.assertEqual(self.mark("It is done now", "!", speech), "!")

    def test_a_rise_asks(self):
        self.assertEqual(self.mark("It is done now", ".", _RISING), "?")
        self.assertEqual(self.mark("It is done now", ".", _FLAT), ".")
        self.assertEqual(self.mark("Okay", ".", _RISING), ".")

    def test_words_decide_first(self):
        self.assertEqual(self.mark("Can you see it", ".", _FLAT), "?")
        self.assertEqual(self.mark("What a day", "?", _FLAT), "?")

    def test_excitement_is_more_than_usual(self):
        self.assertEqual(self.mark("It is done now", ".", _EXCITED), ".", "it doesn't know this voice yet")
        self.assertEqual(self.mark("It is done now", "!", _FLAT), "!")
        self.get_used_to_it()
        self.assertEqual(self.mark("It is done now", ".", _EXCITED), "!")
        self.assertEqual(self.mark("It is done now", "!", _FLAT), ".", "said normally, whatever the model thinks")
        for _ in range(40):
            self.mark("It is done now", ".", _EXCITED)
        self.assertEqual(self.mark("It is done now", ".", _EXCITED), ".", "somebody who always talks like this")

    def test_the_usual_voice_is_known_after_a_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "new", "voice.json")
            self.voice = Voice(path)
            self.get_used_to_it()
            self.voice = Voice(path)
            self.assertEqual(self.mark("It is done now", ".", _EXCITED), "!")
            for _ in range(12):
                self.mark("It is done now", ".", _EXCITED)
            self.assertEqual(self.mark("It is done now", ".", _EXCITED), ".", "somebody else has taken over")

    def test_each_sentence_of_a_phrase_is_judged_by_its_own_words_and_sound(self):
        asked = []

        def end_mark(*sentence):
            asked.append(sentence)
            return "?" if len(asked) == 1 else sentence[1]

        words = [(0.0, 0.4, "It"), (0.4, 0.8, "works."), (2.0, 2.4, "So"), (2.4, 2.8, "stop,"), (2.9, 3.2, "toad!")]
        self.assertEqual(phrase_from_words(words, end_mark=end_mark), "It works? So stop, toad!")
        self.assertEqual([(text, mark) for text, mark, *_ in asked], [("It works", "."), ("So stop, toad", "!")])
        self.assertEqual([round(start, 1) for *_, start, _ in asked], [0.0, 2.0])

    def test_a_pause_in_a_sentence_is_not_its_end(self):
        words = [(0.0, 0.4, "When"), (0.4, 0.8, "it"), (0.8, 1.2, "fails"), (1.9, 2.2, "we"), (2.2, 2.5, "stop")]
        self.assertEqual(phrase_from_words(words, end_mark=lambda *_: "?"), "When it fails. We stop?")
