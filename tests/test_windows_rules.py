"""Windows decisions that need no Windows, so they are tested on both platforms."""
import unittest

from vibekey.windows.devices import MICROPHONE, find_input
from vibekey.windows.key_filter import VK_ESCAPE, VK_TAB, Action, KeyFilter
from vibekey.windows.text import typeable

VK_F13, VK_F14, VK_F15 = 0x7C, 0x7D, 0x7E


class KeyFilterTest(unittest.TestCase):
    def setUp(self):
        self.seen = []
        self.keys = KeyFilter(self.seen.append, "F13", "F14")

    def test_hold_to_talk_ignores_repeats(self):
        self.assertTrue(self.keys.handle(VK_F13, True, 0))
        self.assertTrue(self.keys.handle(VK_F13, True, 1000))
        self.assertTrue(self.keys.handle(VK_F13, True, 1030))
        self.assertTrue(self.keys.handle(VK_F13, False, 1060))
        self.assertEqual(self.seen, [Action.PRESS, Action.STILL_HELD, Action.STILL_HELD, Action.RELEASE])

    def test_other_keys_can_be_chosen(self):
        keys = KeyFilter(self.seen.append, "F15", "none")
        self.assertTrue(keys.handle(VK_F15, True, 0))
        self.assertFalse(keys.handle(VK_F13, True, 0))
        self.assertFalse(keys.handle(VK_F14, True, 0))
        self.assertEqual(self.seen, [Action.PRESS, Action.OTHER, Action.OTHER])

    def test_volume_keys_do_not_touch_the_text(self):
        self.assertFalse(self.keys.handle(0xAF, True, 0))
        self.assertEqual(self.seen, [])

    def test_press_after_a_missed_release(self):
        self.keys.handle(VK_F13, True, 2**32 - 100)
        self.keys.handle(VK_F13, True, 5000)
        self.assertEqual(self.seen, [Action.PRESS, Action.RELEASE, Action.PRESS])

    def test_cancel_once_per_press(self):
        for time_ms, down in ((0, True), (500, True), (600, False), (700, True)):
            self.assertTrue(self.keys.handle(VK_F14, down, time_ms))
        self.assertEqual(self.seen, [Action.CANCEL, Action.CANCEL])

    def test_other_keys_are_noted_and_passed_on(self):
        self.assertFalse(self.keys.handle(0x41, True, 0))
        self.assertFalse(self.keys.handle(0x41, False, 10))
        self.assertEqual(self.seen, [Action.OTHER])

    def test_switching_windows_is_not_an_edit(self):
        self.keys.handle(0xA4, True, 0, alt=True)
        self.keys.handle(VK_TAB, True, 10, alt=True)
        self.keys.handle(VK_ESCAPE, True, 20, alt=True)
        self.keys.handle(0x31, True, 30, win=True)
        self.assertEqual(self.seen, [])
        self.keys.handle(VK_TAB, True, 40)
        self.assertEqual(self.seen, [Action.OTHER])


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
