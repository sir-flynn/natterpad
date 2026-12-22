"""Run with: uv run python -m unittest discover tests"""
import io
import json
import os
import re
import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest import mock

from natterpad import stats
from natterpad.dashboard import render
from natterpad.summary import duration, streaks, total
from natterpad.terminal import fit


class StatsTest(unittest.TestCase):
    def setUp(self):
        self.second = 0
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "state" / "stats.json"

    def record(self, screen, day=19, **changes):
        counts = {"seconds": 2.0, "spoken": 0, "fillers": 0, "retyped": 0, **changes}
        stats.record_phrase(screen, path=self.path, now=datetime(2026, 12, day, 14, 30, self.second), **counts)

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

    def test_a_phrase_is_kept_when_the_file_is_in_use_for_a_moment(self):
        replace, refusals = os.replace, [PermissionError, PermissionError]

        def refuse_twice(*paths):
            if refusals:
                raise refusals.pop()
            replace(*paths)

        with mock.patch.object(stats.os, "replace", refuse_twice):
            self.record("Hello there. ")
        self.assertEqual(stats.load(self.path)["hours"][14], 2)

    def test_nothing_said_is_saved(self):
        self.record("Zebra marmalade. ")
        saved = self.path.read_text().lower()
        self.assertNotIn("zebra", saved)
        self.assertNotIn("marmalade", saved)
        if sys.platform != "win32":  # there the user's own folder is what keeps others out
            self.assertEqual(self.path.stat().st_mode & 0o077, 0)
        self.assertLessEqual({item.name for item in self.path.parent.iterdir()}, {"stats.json", "stats.lock"})

    def test_silence_and_opting_out_are_not_counted(self):
        self.record(" ")
        with mock.patch.dict("os.environ", NATTERPAD_STATS="0"):
            self.record("Hello. ")
        self.assertFalse(self.path.exists())

    def test_damaged_file_is_kept(self):
        self.path.parent.mkdir()
        hours = [0] * 24
        broken = ["{oops", "[]", '{"days": {}}', *map(json.dumps, (
            {"days": {"2026-12-19": 3}, "hours": hours}, {"days": {"2026-12-19": {"typed": None}}, "hours": hours},
            {"days": {"someday": {}}, "hours": hours}, {"days": {}, "hours": ["1"] * 24},
        ))]
        for second, damaged in enumerate(broken):
            with self.subTest(damaged):
                self.second = second
                self.path.write_text(damaged)
                self.record("Hello. ")
                self.assertEqual(stats.load(self.path)["days"]["2026-12-19"]["typed"], 1)
                kept = [item.read_text() for item in self.path.parent.glob("stats-damaged-*")]
                self.assertEqual(len(kept), second + 1)
                self.assertIn(damaged, kept)

    def test_reset_deletes_every_copy(self):
        self.record("Hello. ")
        for name in ("stats.tmp", "stats-damaged-20261219-143000.json"):
            (self.path.parent / name).write_text("old")
        stats.reset(self.path)
        self.assertLessEqual({item.name for item in self.path.parent.iterdir()}, {"stats.lock"})
        self.assertEqual(stats.load(self.path), stats.empty())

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
        shown = render(stats.load(self.path), date(2026, 12, 19))
        self.assertRegex(shown, r"Time saved +1m 30s +1m 30s +1m 30s")
        stats.remember_wpm(80, self.path)
        self.record("b", seconds=0.0, day=20)
        shown = render(stats.load(self.path), date(2026, 12, 19))
        self.assertRegex(shown, r"Time saved +0m 30s")
        self.assertIn("No stats yet", render(stats.empty(), date(2026, 12, 19)))
        self.assertEqual([duration(59.6), duration(3700), duration(-5)], ["1m 00s", "1h 01m", "-0m 05s"])

    def test_colour_changes_nothing_but_colour(self):
        self.record("one two three ")
        data = stats.load(self.path)
        plain, coloured = (render(data, date(2026, 12, 19), colour=colour) for colour in (False, True))
        self.assertNotIn("\033", plain)
        self.assertEqual(re.sub(r"\033\[[0-9;]*m", "", coloured), plain)
        self.assertLessEqual(max(map(len, plain.splitlines())), 79)

    def test_plain_characters_where_blocks_cannot_be_shown(self):
        self.record("one two three ")
        with mock.patch("sys.stdout", io.TextIOWrapper(io.BytesIO(), encoding="cp1252")):
            fit(render(stats.load(self.path), date(2026, 12, 19))).encode("cp1252")


if __name__ == "__main__":
    unittest.main()
