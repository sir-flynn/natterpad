"""Run with: uv run python -m unittest discover tests"""
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest import mock

from vibekey import stats
from vibekey.report import duration, render, streaks, total


class StatsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "state" / "stats.json"

    def record(self, screen, day=19, **changes):
        counts = {"seconds": 2.0, "spoken": 0, "fillers": 0, "retyped": 0, **changes}
        stats.record_phrase(screen, path=self.path, now=datetime(2026, 12, day, 14, 30), **counts)

    def test_counts_add_up_by_day(self):
        self.record("Send it to Sam. ", spoken=5, fillers=1, retyped=3)
        self.record("Thanks. ", seconds=1.0)
        self.record("Hello there. ", day=20)
        data = stats.load(self.path)
        self.assertEqual(data["days"]["2026-12-19"], {
            "phrases": 2, "spoken": 6, "typed": 5, "characters": 22, "seconds": 3.0,
            "fillers": 1, "corrected": 1, "retyped": 3, "longest": 4,
        })
        self.assertEqual(data["hours"][14], 7)
        self.assertEqual(total(data["days"], date(2026, 12, 20))["typed"], 2)

    def test_nothing_said_is_saved(self):
        self.record("Zebra marmalade. ")
        saved = self.path.read_text().lower()
        self.assertNotIn("zebra", saved)
        self.assertNotIn("marmalade", saved)
        self.assertEqual(self.path.stat().st_mode & 0o077, 0)
        self.assertEqual([item.name for item in self.path.parent.iterdir()], ["stats.json"])

    def test_silence_and_opting_out_are_not_counted(self):
        self.record(" ")
        with mock.patch("vibekey.stats.STATS_ENABLED", False):
            self.record("Hello. ")
        self.assertFalse(self.path.exists())

    def test_damaged_file_is_kept(self):
        self.path.parent.mkdir()
        for damaged in ("{oops", "[]", '{"days": {}}'):
            with self.subTest(damaged):
                self.path.write_text(damaged)
                self.record("Hello. ")
                self.assertEqual(stats.load(self.path)["days"]["2026-12-19"]["typed"], 1)
                self.assertEqual(self.path.with_suffix(".damaged").read_text(), damaged)

    def test_unwritable_folder_does_not_raise(self):
        self.path.parent.write_text("a file, not a folder")
        self.record("Hello. ")

    def test_streaks(self):
        days = dict.fromkeys(("2026-12-10", "2026-12-11", "2026-12-12", "2026-12-18", "2026-12-19"), {})
        self.assertEqual(streaks(days, date(2026, 12, 20)), (2, 3))
        self.assertEqual(streaks(days, date(2026, 12, 21)), (0, 3))
        self.assertEqual(streaks({}, date(2026, 12, 21)), (0, 0))

    def test_report(self):
        self.record("a" * 400, seconds=30.0)  # 400 characters take two minutes at 40 wpm
        shown = render(stats.load(self.path), date(2026, 12, 19), 40)
        self.assertRegex(shown, r"Time saved +1m 30s +1m 30s +1m 30s")
        self.assertIn("No stats yet", render(stats.empty(), date(2026, 12, 19), 40))
        self.assertEqual([duration(59.6), duration(3700), duration(-5)], ["1m 00s", "1h 01m", "-0m 05s"])


if __name__ == "__main__":
    unittest.main()
