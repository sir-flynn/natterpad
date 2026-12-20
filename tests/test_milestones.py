import tempfile
import threading
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from natterpad import milestones, stats
from natterpad.milestones import Milestones, reached


class ReachedTest(unittest.TestCase):
    def test_round_numbers(self):
        for before, now, expected in ((0, 999, None), (990, 1000, 1000), (1000, 1010, None), (2400, 2600, 2500),
                                      (900, 2600, 2500), (4999, 5001, 5000), (5001, 9999, None), (9990, 10020, 10000),
                                      (14999, 15000, 15000), (0, 0, None)):
            with self.subTest(before=before, now=now):
                self.assertEqual(reached(before, now), expected)


class MilestonesTest(unittest.TestCase):
    def setUp(self):
        self.words, self.day, self.busy = 980, date(2026, 12, 20), False
        self.popup = mock.Mock()
        self.milestones = Milestones(lambda: self.busy, self.popup)
        for name, value in (("words_today", lambda: self.words), ("_SETTLE", 0.01),
                            ("date", mock.Mock(today=lambda: self.day))):
            patcher = mock.patch.object(milestones, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def look(self, words):
        self.words = words
        self.milestones.check()
        shown = [call.args[0] for call in self.popup.show.call_args_list]
        self.popup.reset_mock()
        return ["".join(piece.text for piece in view.cards[0]) for view in shown]

    def test_each_is_celebrated_once(self):
        self.assertEqual(self.look(980), [])
        self.assertEqual(self.look(1003), ["1,000 words today. Nicely said!"])
        self.assertEqual(self.look(1050), [])

    def test_a_restart_celebrates_nothing_again(self):
        self.assertEqual(self.look(1200), [])

    def test_a_new_day_begins_at_nothing(self):
        self.look(1200)
        self.day = date(2026, 12, 21)
        self.assertEqual(self.look(20), [])
        self.assertEqual(len(self.look(1001)), 1)

    def test_it_waits_while_a_phrase_is_on_its_way(self):
        self.look(980)
        self.busy = True
        self.assertEqual(self.look(1003), [])
        self.busy = False
        self.assertEqual(len(self.look(1010)), 1)

    def test_it_looks_after_each_phrase(self):
        shown = threading.Event()
        self.popup.show = lambda _view: shown.set()
        self.milestones.check()
        self.milestones.start()
        self.words = 1000
        self.milestones.phrase_done()
        self.assertTrue(shown.wait(5))


class WordsTodayTest(unittest.TestCase):
    def test_reads_the_saved_count(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "stats.json")
            with mock.patch.object(milestones, "load", lambda: stats.load(path)):
                self.assertEqual(milestones.words_today(), 0)
                stats.record_phrase("three more words", seconds=1, spoken=3, fillers=0, retyped=0, path=path)
                self.assertEqual(milestones.words_today(), 3)
