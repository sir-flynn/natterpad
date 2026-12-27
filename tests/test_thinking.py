"""How somebody's thoughts flow."""
import json
import queue
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

from natterpad import thinking, worker
from natterpad.config import SAMPLE_RATE
from natterpad.stats import load, record_phrase
from natterpad.thinking import MEASURES, SPAN, Thinking, Timing, time_words
from natterpad.transcriber import Review

_NOW = datetime(2026, 12, 22, 21)
_VARIED = " ".join(f"word{number}" for number in range(SPAN))


class ThinkingTest(unittest.TestCase):
    def setUp(self):
        timer = mock.patch.object(thinking.threading, "Timer")
        self.timer = timer.start()
        self.addCleanup(timer.stop)
        self.thinking = Thinking()

    def say(self, text, timing=Timing()):
        self.thinking.begin()
        self.thinking.end()
        return self.thinking.measure(text, timing)

    def test_a_silence_between_two_words_is_a_hesitation(self):
        words = [(1.0, 1.4, "So"), (1.5, 2.0, "I"), (3.0, 3.5, "think"), (3.79, 4.0, "yes")]
        said, talked, silent = time_words(words)
        self.assertEqual((said, round(talked, 6), round(silent, 6)), (4, 2.0, 1.0))
        self.assertEqual(time_words([]), Timing())

    def test_a_silence_after_a_sentence_is_neither_talk_nor_hesitation(self):
        for word in (" Yes.", "Yes?", "Yes! "):
            said, talked, silent = time_words([(0.0, 0.5, word), (1.5, 2.0, "So"), (2.5, 3.0, "I")])
            self.assertEqual((said, talked, silent), (3, 1.5, 0.5))

    def test_variety_is_counted_over_every_fifty_words(self):
        self.assertEqual(self.say(_VARIED + " word0", Timing(51, 20.5, 3.5)),
                         {"said": 51, "talked": 20.5, "silent": 3.5, "spans": 2, "different": 2 * SPAN})
        self.thinking.forget()
        self.assertEqual(self.say("The the THE, the. " * SPAN)["different"], 4 * SPAN - SPAN + 1)

    def test_words_are_compared_across_phrases_but_not_across_a_break(self):
        half = " ".join(["again"] * (SPAN // 2))
        self.say(half)
        self.assertEqual(self.say(half)["spans"], 1)
        self.thinking.forget()
        self.assertEqual(self.say(half)["spans"], 0)

    def test_no_word_is_kept(self):
        self.say("secret")
        self.assertNotIn("secret", repr(vars(self.thinking)))

    def test_it_forgets_after_a_minute_of_quiet_but_not_while_somebody_talks(self):
        self.say("one two")
        self.timer.return_value.cancel.reset_mock()
        self.thinking.begin()
        self.timer.return_value.cancel.assert_called_once_with()
        self.timer.reset_mock()
        self.thinking.measure("three", Timing())
        self.timer.assert_not_called()
        self.thinking.end()
        seconds, forget = self.timer.call_args.args
        self.assertEqual((seconds, len(self.thinking._recent)), (60, 3))
        forget()
        self.assertEqual(len(self.thinking._recent), 0)

    def test_words_that_are_typed_late_are_forgotten_too(self):
        self.thinking.begin()
        self.thinking.end()
        self.thinking.forget()
        self.timer.reset_mock()
        self.thinking.measure("late", Timing())
        self.timer.assert_called_once()

    def test_the_sums_are_saved_as_numbers_beside_the_counts(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "stats.json")
            for silent in (1.25, 2.5):
                timing = Timing(SPAN, 20.0, silent)
                record_phrase(_VARIED, 5.0, SPAN, 0, 0, self.say(_VARIED, timing), path=path, now=_NOW)
            record_phrase("without", 1.0, 1, 0, 0, path=path, now=_NOW)
            day = load(path)["days"]["2026-12-22"]
            self.assertEqual([day[name] for name in MEASURES], [2 * SPAN, 40, 3.75, 1 + SPAN, (1 + SPAN) * SPAN])
            self.assertNotIn("word", json.dumps(day))


class WorkerThinkingTest(unittest.TestCase):
    """The whole worker."""

    def run_phrases(self, *phrases, on=("mind", "stats")):
        jobs, saved = queue.Queue(), []
        for text in phrases:
            samples = np.zeros(2 * SAMPLE_RATE, dtype=np.float32)
            jobs.put(SimpleNamespace(aborted=text is None, released=True, pressed_at=0, released_at=1, text=text or "",
                                     keypad=True, cuts=[], screen=text or "", retyped=0, samples=lambda s=samples: s,
                                     stop=lambda: None))

        def settle(rec, _text, on_typed):
            if rec.text:
                on_typed()

        class Finished(BaseException):
            pass

        def next_phrase(jobs, _transcriber):
            if jobs.empty():
                raise Finished
            return jobs.get()
        session = mock.Mock(stale=lambda _rec: False, settle=settle)
        review = Review("", 0, 0, timing=Timing(3, 2.0, 0.5))
        transcriber = SimpleNamespace(extend=lambda *_: ("", 0.0), review=lambda _samples, _keypad: review)
        with mock.patch.multiple(worker, is_on={*on, "correction"}.__contains__, _next_phrase=next_phrase,
                                 _wake=mock.Mock(), LiveCount=mock.Mock(),
                                 record_phrase=lambda *counts: saved.append(counts[-1])), \
                mock.patch.object(thinking.threading, "Timer") as timer, self.assertRaises(Finished):
            worker.dictation_worker(jobs, transcriber, SimpleNamespace(current=session), mock.Mock(), mock.Mock(),
                                    mock.Mock())
        self.assertGreaterEqual(timer.return_value.start.call_count, len(phrases), "whatever becomes of them")
        return saved

    def test_what_the_review_timed_is_saved(self):
        saved = self.run_phrases("one", None, "", "two")
        self.assertEqual([(day["said"], day["talked"], day["silent"]) for day in saved], [(3, 2.0, 0.5)] * 2)

    def test_nothing_is_measured_unless_it_is_wanted(self):
        for on in (("mind",), ("stats",), ()):
            self.assertEqual(self.run_phrases("one", "two", on=on), [None, None])


if __name__ == "__main__":
    unittest.main()
