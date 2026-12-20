import json
import os
import tempfile
import unittest
from pathlib import Path

from natterpad.usual_voice import Usual, load, save


class UsualVoiceTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name, "state", "voice.json")

    def test_two_numbers_are_kept(self):
        self.assertIsNone(load(self.path))
        self.assertEqual(save(Usual(1.94, -20.66), None, self.path), Usual(1.94, -20.66))
        self.assertEqual(json.loads(self.path.read_text()), {"height": 1.9, "loudness": -20.7})
        self.assertEqual(load(self.path), Usual(1.9, -20.7))
        if os.name == "posix":
            self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_small_changes_are_not_saved(self):
        saved = save(Usual(2, -20), None, self.path)
        self.assertEqual(save(Usual(2.4, -20.4), saved, self.path), saved)
        self.assertEqual(load(self.path), saved)
        self.assertEqual(save(Usual(2, -21), saved, self.path), Usual(2, -21))
        self.assertEqual(load(self.path), Usual(2, -21))

    def test_a_damaged_file_means_starting_again(self):
        self.path.parent.mkdir()
        for text in ("", "[]", "{}", '{"height": 1}', '{"height": "x", "loudness": 1}', "null",
                     '{"height": NaN, "loudness": -20}', '{"height": 2, "loudness": NaN}', '{"height": 1e999, "loudness": -20}',
                     "[" * 100_000, '{"height": 1' + "0" * 400 + ', "loudness": -20}', '{"height": 90, "loudness": -20}',
                     '{"height": 2, "loudness": 5}'):
            self.path.write_text(text)
            with self.subTest(text[:40]):
                self.assertIsNone(load(self.path))

    def test_a_failure_to_save_is_survived(self):
        self.path.parent.write_text("a file where the folder should be")
        with self.assertLogs("natterpad.usual_voice", "WARNING"):
            self.assertIsNone(save(Usual(2, -20), None, self.path))
