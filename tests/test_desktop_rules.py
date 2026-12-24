"""Decisions shared by Windows and macOS, tested on every platform."""
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from natterpad.desktop import model
from natterpad.desktop.devices import MICROPHONE, find_all, find_default, find_input
from natterpad.desktop.phrase_watch import ClickFilter, PhraseWatch
from natterpad.desktop.text import typeable

if sys.platform != "linux":
    from natterpad.desktop.engine import Engine


@unittest.skipIf(sys.platform == "linux", "needs the Windows and Mac libraries")
class EnterTest(unittest.TestCase):
    def test_enter_never_follows_the_user_to_another_window(self):
        for windows, sent in ((["first", "first"], 2), (["first", "second"], 1), (["second"], 0)):
            enter = mock.Mock(side_effect=[False, True])  # Alt is held at first, as while switching windows
            engine = SimpleNamespace(_disturb=lambda: None, _typer=SimpleNamespace(enter=enter),
                                     _focus=SimpleNamespace(window=iter(windows).__next__))
            with mock.patch.object(Engine._pass_on_enter.__globals__["log"], "warning") as warning:
                Engine._pass_on_enter(engine, "first")
            self.assertEqual((enter.call_count, warning.called), (sent, sent < 2), windows)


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


    def test_the_default_input_unless_it_hears_the_speakers(self):
        devices = self.devices(("Microphone (AU05)", 2, 2), ("Microphone (Webcam)", 2, 1), ("Speakers", 2, 0),
                               ("Speakers [Loopback]", 2, 2), ("Stereo Mix (Realtek)", 2, 2))
        chosen = [find_default(devices, {"default_input_device": index}) for index in (1, 2, 3, 4, -1)]
        self.assertEqual(chosen, [1, None, None, None, None])
        self.assertEqual(find_all(devices, 2), {"Microphone (AU05)": 0, "Microphone (Webcam)": 1})
        self.assertEqual(find_all([*devices, devices[1] | {"index": 9}], 2)["Microphone (Webcam)"], 1)
        self.assertEqual(find_all(devices, 0), {})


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


class PhraseWatchTest(unittest.TestCase):
    def test_a_failure_ends_the_recording_but_not_the_watch(self):
        ticks, released, going_on = [], [], threading.Event()

        def tick():
            ticks.append(True)
            if len(ticks) == 1:
                raise RuntimeError("dictated words")
            going_on.set()

        still = SimpleNamespace(clicked=lambda: False, window=lambda: "1", clicks_move_cursor=lambda: True)
        with self.assertLogs("natterpad.desktop.phrase_watch", "ERROR") as logs:
            watch = PhraseWatch(lambda: not going_on.is_set(), self.fail, tick, lambda: released.append(True),
                                still, still, 0.001)
            watch.wake()
            self.assertTrue(going_on.wait(5))
        self.assertEqual(released, [True])
        self.assertNotIn("dictated", "".join(logs.output))
