"""How somebody's thoughts flow."""
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from natterpad import thinking, worker
from natterpad.stats import load, record_phrase
from natterpad.thinking import MEASURES, SPAN, Thinking

_NOW = datetime(2026, 12, 22, 21)
_VARIED = " ".join(f"word{number}" for number in range(SPAN))


class ThinkingTest(unittest.TestCase):
    def setUp(self):
        timer = mock.patch.object(thinking.threading, "Timer")
        self.timer = timer.start()
        self.addCleanup(timer.stop)
        self.thinking = Thinking()

    def test_the_gap_runs_from_letting_go_to_pressing_again(self):
        gaps = [self.thinking.measure("hello", *times)["gap_seconds"] for times in ((0, 10), (12.5, 20), (100, 110))]
        self.assertEqual(gaps, [0, 2.5, 0], "nothing before the first one, and a break is not a thought")

    def test_variety_is_counted_over_every_fifty_words(self):
        self.assertEqual(self.thinking.measure(_VARIED + " word0", 0, 10),
                         {"gaps": 0, "gap_seconds": 0, "spans": 2, "different": 2 * SPAN})
        self.assertEqual(Thinking().measure("The the THE, the. " * SPAN, 0, 10)["different"], 4 * SPAN - SPAN + 1)

    def test_words_are_compared_across_phrases_but_not_across_a_break(self):
        half = " ".join(["again"] * (SPAN // 2))
        self.thinking.measure(half, 0, 10)
        self.assertEqual(self.thinking.measure(half, 12, 20)["spans"], 1)
        self.assertEqual(self.thinking.measure(half, 200, 210)["spans"], 0)

    def test_no_word_is_kept(self):
        self.thinking.measure("secret", 0, 10)
        self.assertNotIn("secret", repr(vars(self.thinking)))

    def test_it_forgets_after_a_minute_of_quiet(self):
        self.thinking.measure("one two", 0, 10)
        self.thinking.measure("three", 12, 20)
        self.timer.return_value.cancel.assert_called_once_with()
        seconds, forget = self.timer.call_args.args
        self.assertEqual((seconds, len(self.thinking._recent)), (60, 3))
        forget()
        self.assertEqual(len(self.thinking._recent), 0)
        self.assertEqual(self.thinking.measure("four", 21, 30)["gaps"], 0)

    def test_a_cancelled_phrase_is_no_pause(self):
        self.thinking.measure("one", 0, 10)
        self.thinking.measure("", 12, 30)
        self.assertEqual(self.thinking.measure("two", 33, 40)["gap_seconds"], 3)

    def test_it_is_saved_only_when_it_is_wanted(self):
        rec = SimpleNamespace(screen=_VARIED, pressed_at=0.0, released_at=9.0)
        for wanted in ({"mind", "stats"}, {"mind"}, {"stats"}):
            with mock.patch.object(worker, "is_on", wanted.__contains__):
                self.assertEqual(worker._measure(rec, self.thinking) is not None, len(wanted) == 2)
        self.assertEqual(len(self.thinking._recent), 0, "and forgotten once it is turned off")

    def test_the_sums_are_saved_as_numbers_beside_the_counts(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "stats.json")
            for times in ((0, 10), (12.5, 20)):
                record_phrase(_VARIED, 5.0, SPAN, 0, 0, self.thinking.measure(_VARIED, *times), path=path, now=_NOW)
            record_phrase("without", 1.0, 1, 0, 0, path=path, now=_NOW)
            day = load(path)["days"]["2026-12-22"]
            self.assertEqual([day[name] for name in MEASURES], [1, 2.5, 1 + SPAN, (1 + SPAN) * SPAN])
            self.assertNotIn("word", json.dumps(day))


if __name__ == "__main__":
    unittest.main()
