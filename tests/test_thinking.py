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
from natterpad.thinking import MEASURES, SPAN, Thinking
from natterpad.transcriber import Review

_NOW = datetime(2026, 12, 22, 21)
_VARIED = " ".join(f"word{number}" for number in range(SPAN))


class ThinkingTest(unittest.TestCase):
    def setUp(self):
        timer = mock.patch.object(thinking.threading, "Timer")
        self.timer = timer.start()
        self.addCleanup(timer.stop)
        self.thinking = Thinking()

    def say(self, text, pressed_at, released_at):
        pause = self.thinking.begin(pressed_at)
        self.thinking.end(released_at)
        return self.thinking.measure(text, pause)

    def test_the_pause_runs_from_letting_go_to_pressing_again(self):
        pauses = [self.say("hello", *times)["gap_seconds"] for times in ((0, 10), (12.5, 20), (100, 110))]
        self.assertEqual(pauses, [0, 2.5, 0], "nothing before the first one, and a break is not a thought")

    def test_variety_is_counted_over_every_fifty_words(self):
        self.assertEqual(self.say(_VARIED + " word0", 0, 10),
                         {"gaps": 0, "gap_seconds": 0, "spans": 2, "different": 2 * SPAN})
        self.assertEqual(self.say("The the THE, the. " * SPAN, 100, 110)["different"], 4 * SPAN - SPAN + 1)

    def test_words_are_compared_across_phrases_but_not_across_a_break(self):
        half = " ".join(["again"] * (SPAN // 2))
        self.say(half, 0, 10)
        self.assertEqual(self.say(half, 12, 20)["spans"], 1)
        self.assertEqual(self.say(half, 200, 210)["spans"], 0)

    def test_no_word_is_kept(self):
        self.say("secret", 0, 10)
        self.assertNotIn("secret", repr(vars(self.thinking)))

    def test_it_forgets_after_a_minute_of_quiet_but_not_while_somebody_talks(self):
        self.say("one two", 0, 10)
        self.timer.return_value.cancel.reset_mock()
        pause = self.thinking.begin(12)
        self.timer.return_value.cancel.assert_called_once_with()
        self.timer.reset_mock()
        self.thinking.measure("three", pause)
        self.timer.assert_not_called()
        self.thinking.end(200)
        seconds, forget = self.timer.call_args.args
        self.assertEqual((seconds, len(self.thinking._recent)), (60, 3))
        forget()
        self.assertEqual(len(self.thinking._recent), 0)
        self.assertIsNone(self.thinking.begin(201))

    def test_words_that_are_typed_late_are_forgotten_too(self):
        pause = self.thinking.begin(0)
        self.thinking.end(10)
        self.thinking.forget()
        self.timer.reset_mock()
        self.thinking.measure("late", pause)
        self.timer.assert_called_once()

    def test_the_sums_are_saved_as_numbers_beside_the_counts(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "stats.json")
            for times in ((0, 10), (12.5, 20)):
                record_phrase(_VARIED, 5.0, SPAN, 0, 0, self.say(_VARIED, *times), path=path, now=_NOW)
            record_phrase("without", 1.0, 1, 0, 0, path=path, now=_NOW)
            day = load(path)["days"]["2026-12-22"]
            self.assertEqual([day[name] for name in MEASURES], [1, 2.5, 1 + SPAN, (1 + SPAN) * SPAN])
            self.assertNotIn("word", json.dumps(day))


class WorkerThinkingTest(unittest.TestCase):
    """The whole worker, with phrases that end in every way."""

    def run_phrases(self, *phrases, on=("mind", "stats")):
        jobs, saved = queue.Queue(), []
        for text, pressed_at, released_at in phrases:
            samples = np.zeros(2 * SAMPLE_RATE, dtype=np.float32)
            jobs.put(SimpleNamespace(aborted=text is None, released=True, pressed_at=pressed_at,
                                     released_at=released_at, text=text or "", screen=text or "", retyped=0,
                                     samples=lambda s=samples: s, stop=lambda: None))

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
        transcriber = SimpleNamespace(extend=lambda *_: ("", 0.0), review=lambda _samples: Review("", 0, 0))
        with mock.patch.multiple(worker, is_on=on.__contains__, _next_phrase=next_phrase, _wake=mock.Mock(),
                                 LiveCount=mock.Mock(), record_phrase=lambda *counts: saved.append(counts[-1])), \
                self.assertRaises(Finished):
            worker.dictation_worker(jobs, transcriber, SimpleNamespace(current=session), mock.Mock(), mock.Mock(),
                                    mock.Mock())
        return saved

    def test_talking_that_came_to_nothing_is_no_pause(self):
        saved = self.run_phrases(("one", 0, 10), (None, 12, 30), ("two", 33, 40), ("", 42, 50), ("three", 54, 60))
        self.assertEqual([(day["gaps"], day["gap_seconds"]) for day in saved], [(0, 0), (1, 3), (1, 4)])

    def test_a_long_phrase_keeps_the_pause_before_it(self):
        saved = self.run_phrases(("one", 0, 10), ("two", 14, 200), ("three", 203, 210))
        self.assertEqual([day["gap_seconds"] for day in saved], [0, 4, 3])

    def test_nothing_is_measured_unless_it_is_wanted(self):
        for on in (("mind",), ("stats",), ()):
            self.assertEqual(self.run_phrases(("one", 0, 10), ("two", 12, 20), on=on), [None, None])


if __name__ == "__main__":
    unittest.main()
