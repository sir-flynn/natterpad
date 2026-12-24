"""Noticing that an open stats window has to change."""
import tempfile
import time
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from natterpad import microphones, stats
from natterpad.desktop import stats_watch
from natterpad.desktop.clicks import Page
from natterpad.live_count import LiveCount

_SECONDS = 10


class StatsWatchTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path, self.live = Path(folder.name, "stats.json"), Path(folder.name, "talking.json")
        for name, stand_in in (("STATS_FILE", self.path), ("LIVE_FILE", self.live),
                               ("draw_page", lambda *_: self.draw())):
            patcher = patch.object(stats_watch, name, stand_in)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.drawings = 0
        self.draw = self.count
        self.watch = stats_watch.StatsWatch(None, 1.0, Page.STATS, None)
        self.watch.draw()

    def count(self):
        self.drawings += 1
        return f"drawing {self.drawings}"

    def break_down(self):
        raise OSError("private words")

    def record(self):
        stats.record_phrase("Hello there.", 2.0, 2, 0, 0, path=self.path)

    def next(self):
        """What it draws because of a change. It has to start with the first question."""
        self.assertIsNone(self.watch.newer())
        self.watch._drawing.join(_SECONDS)
        return self.watch.newer()

    def test_each_phrase_is_drawn_once(self):
        for number in (2, 3):
            self.record()
            self.assertEqual(self.next(), f"drawing {number}")
            self.assertIsNone(self.watch.newer())
        self.assertEqual(self.drawings, 3)

    def test_each_new_word_is_drawn_while_somebody_talks(self):
        live = LiveCount(self.live)
        for number, text in ((2, "hello"), (3, "hello there"), (4, "hello there Sam")):
            live.update("phrase", text, 1.0, 1.0)
            self.assertEqual(self.next(), f"drawing {number}")

    def test_a_microphone_that_is_plugged_in_is_drawn(self):
        there = ["Yeti"]
        self.addCleanup(microphones.provide, list)
        microphones.provide(lambda: list(there))
        self.watch._page = Page.MICROPHONES
        self.watch.draw()
        self.assertIsNone(self.watch.newer())
        there.append("Headset")
        self.assertEqual(self.next(), "drawing 3")

    def test_nothing_is_drawn_without_a_change(self):
        for _ in range(5):
            self.assertIsNone(self.watch.newer())
        self.assertIsNone(self.watch._drawing)

    def test_a_reset_and_a_new_day_are_drawn(self):
        self.record()
        self.next()
        stats.reset(self.path)
        self.assertEqual(self.next(), "drawing 3")
        with patch.object(stats_watch, "date") as calendar:
            calendar.today.return_value = date(2030, 1, 1)
            self.assertEqual(self.next(), "drawing 4")

    def test_a_phrase_saved_during_the_drawing_is_not_missed(self):
        def draw():
            self.draw = self.count
            self.record()
            return "old"
        self.draw = draw
        self.record()
        self.assertEqual(self.next(), "old")
        self.assertEqual(self.next(), "drawing 2")

    def test_a_slow_drawing_is_not_waited_for(self):
        self.draw = lambda: time.sleep(0.5)
        self.record()
        start = time.monotonic()
        self.assertIsNone(self.watch.newer())
        self.assertIsNone(self.watch.newer())
        self.assertLess(time.monotonic() - start, 0.4)
        self.watch._drawing.join(_SECONDS)

    def test_a_file_that_is_in_use_for_a_moment_is_drawn_after_all(self):
        def draw():
            self.draw = self.count
            raise PermissionError
        self.draw = draw
        self.record()
        with self.assertNoLogs(level="WARNING"):
            self.assertEqual(self.next(), "drawing 2")

    def test_a_failure_is_logged_without_its_words_and_the_next_phrase_is_drawn(self):
        self.draw = self.break_down
        self.record()
        with self.assertLogs(level="WARNING") as logs:
            self.assertIsNone(self.next())
        self.assertIn("OSError", logs.output[0])
        self.assertNotIn("private", logs.output[0])
        self.assertIsNone(self.watch.newer())
        self.draw = self.count
        self.record()
        self.assertEqual(self.next(), "drawing 2")


if __name__ == "__main__":
    unittest.main()
