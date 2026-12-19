"""Decisions shared by Windows and macOS, tested on every platform."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from natterpad.desktop import model
from natterpad.desktop.devices import MICROPHONE, find_input
from natterpad.desktop.phrase_watch import ClickFilter
from natterpad.desktop.text import typeable


class TypeableTest(unittest.TestCase):
    def test_one_backspace_per_character(self):
        self.assertEqual(typeable("Cafe\u0301 costs £5 — “ok”…"), "Café costs £5 - \"ok\"...")
        self.assertEqual(typeable("a\r\x1b\x08\x00\u200d\u200bb"), "ab")
        self.assertEqual(typeable("one\ntwo\u00a0three 😀"), "one two three ")


class MicrophoneTest(unittest.TestCase):
    def devices(self, *names):
        return [{"index": index, "name": name, "hostapi": api, "max_input_channels": channels}
                for index, (name, api, channels) in enumerate(names)]

    def test_only_the_au05_input(self):
        devices = self.devices(("Microphone (AU05)", 0, 2), ("Microphone (Webcam)", 2, 1), ("Speakers (AU05)", 2, 0),
                               ("Speakers (AU05) [Loopback]", 2, 2), ("Microphone (2- AU05)", 2, 2))
        self.assertEqual(find_input(devices, 2, MICROPHONE), 4)
        self.assertIsNone(find_input(devices[:4], 2, MICROPHONE))


class ModelTest(unittest.TestCase):
    def test_an_unfinished_download_is_continued(self):
        pinned = model.Setup("cpu", "int8", "someone/model", "abc")
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(model, "snapshot_download") as fetch:
            fetch.return_value = folder
            for name in ("config.json", "model.bin", "vocabulary.txt"):
                Path(folder, name).touch()
            model._fetch(pinned, Path(folder), print)
            self.assertEqual(fetch.call_count, 2, "the tokenizer is missing, so the network is used")
            Path(folder, "tokenizer.json").touch()
            model._fetch(pinned, Path(folder), print)
            self.assertEqual(fetch.call_count, 3)


class ClickFilterTest(unittest.TestCase):
    def test_only_clicks_inside_the_window_in_use(self):
        clicks = ClickFilter()
        self.assertTrue(clicks.moves_cursor(True, "1", "1", 100.0))
        self.assertFalse(clicks.moves_cursor(True, "1", "2", 100.1), "a click that switches away")
        self.assertFalse(clicks.moves_cursor(False, "2", "2", 100.2))
        self.assertFalse(clicks.moves_cursor(True, "1", "1", 100.3), "the click that switches back")
        self.assertTrue(clicks.moves_cursor(True, "1", "1", 101.0))
