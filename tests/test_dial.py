"""Turning the keypad's dial."""
import os
import sys
import unittest
from unittest import mock

if sys.platform != "linux":
    raise unittest.SkipTest("Linux only")

from evdev import InputEvent
from evdev import ecodes as e

from natterpad.linux.keypad import Keypad


class DialTest(unittest.TestCase):
    def setUp(self):
        self.device, self.out, self.other = mock.Mock(), mock.Mock(), mock.Mock()
        self.keypad = Keypad(self.device, self.out, self.fail, self.fail, self.fail, self.other, self.fail)

    def send(self, setting, *keys):
        """What the window gets."""
        self.device.read_loop.return_value = [InputEvent(0, 0, e.EV_KEY, code, value) for code, value in keys]
        with mock.patch.dict(os.environ, NATTERPAD_DIAL=setting):
            self.keypad.run()
        sent = []
        for name, args, _ in self.out.method_calls:
            if name == "write":
                sent.append(args[1:])
            elif name == "write_event":
                sent.append((args[0].code, args[0].value))
        self.out.reset_mock()
        return sent

    def test_each_click_moves_by_a_word(self):
        for arrow in (e.KEY_LEFT, e.KEY_RIGHT):
            move = [(e.KEY_LEFTCTRL, 1), (arrow, 1), (arrow, 0), (e.KEY_LEFTCTRL, 0)]
            self.assertEqual(self.send("word", *[(arrow, 1), (arrow, 0)] * 2), move * 2)
        self.assertEqual(self.other.call_count, 4, "the cursor has moved each time")

    def test_by_a_letter(self):
        click = [(e.KEY_LEFT, 1), (e.KEY_LEFT, 0)]
        self.assertEqual(self.send("letter", *click), click)

    def test_a_change_of_setting_in_mid_click(self):
        self.assertEqual(self.send("letter", (e.KEY_LEFT, 1)), [(e.KEY_LEFT, 1)])
        self.assertEqual(self.send("word", (e.KEY_LEFT, 0)), [(e.KEY_LEFT, 0)])
        self.assertEqual(len(self.send("word", (e.KEY_LEFT, 1))), 4)
        self.assertEqual(self.send("letter", (e.KEY_LEFT, 0)), [])

    def test_other_keys_are_passed_on(self):
        press = [(e.KEY_BACKSPACE, 1), (e.KEY_BACKSPACE, 0)]
        self.assertEqual(self.send("word", *press), press)
