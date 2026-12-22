"""The dial's arrow keys in a real text box, next to the keyboard hook."""
import queue
import sys
import time
import unittest
from unittest import mock

if sys.platform != "win32":
    raise unittest.SkipTest("Windows only")

import tkinter

from natterpad.desktop.actions import Action
from natterpad.windows import dial, typer
from natterpad.windows.key_filter import KeyFilter
from natterpad.windows.keyboard_hook import KeyboardHook
from natterpad.windows.winapi import VK_LEFT, VK_RIGHT

_TEXT = "one two three four"


class DialTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.actions = queue.Queue()
        KeyboardHook(KeyFilter(cls.actions.put, "F13", "F14", lambda: False)).start()
        cls.ours = mock.patch.object(dial, "_is_keypad", return_value=True).start()  # sent keys have no device
        cls.word = mock.patch.object(dial, "get", return_value="word").start()
        cls.addClassCleanup(mock.patch.stopall)
        dial.Dial().start()

    def setUp(self):
        self.root = tkinter.Tk()
        self.addCleanup(self.root.destroy)
        self.root.geometry("400x200+100+100")
        self.root.attributes("-topmost", True)
        self.box = tkinter.Text(self.root)
        self.box.pack()
        self.box.insert("1.0", _TEXT)
        self.pump(0.5)
        self.root.focus_force()
        self.box.focus_force()
        self.pump(0.5)
        self.ours.return_value, self.word.return_value = True, "word"

    def pump(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.root.update()
            time.sleep(0.005)

    def turn(self, arrow, clicks=1):
        """Where the cursor is after turning the dial."""
        with mock.patch.object(typer, "OWN_KEYS", 0):  # as from a keyboard
            keys = typer._arrow(arrow)
        for _ in range(clicks):
            typer._send(keys)
            self.pump(0.05)
        self.pump(0.3)
        return int(self.box.index("insert").split(".")[1])

    def put(self, column):
        self.box.mark_set("insert", f"1.{column}")

    def test_each_click_moves_by_a_word(self):
        self.put(len(_TEXT))
        self.assertEqual([self.turn(VK_LEFT) for _ in range(4)], [14, 8, 4, 0])
        self.assertEqual(self.turn(VK_LEFT), 0, "it stays at the start")

    def test_from_inside_and_next_to_a_word(self):
        for start, end in (10, 8), (9, 8), (8, 4), (7, 4):
            with self.subTest(start=start):
                self.put(start)
                self.assertEqual(self.turn(VK_LEFT), end)

    def test_right_goes_as_far_as_ctrl_does(self):
        self.put(0)
        self.root.update()
        self.box.event_generate("<<NextWord>>")
        expected = int(self.box.index("insert").split(".")[1])
        self.put(0)
        self.assertEqual(self.turn(VK_RIGHT), expected)

    def test_other_keyboards_and_the_letter_setting_are_left_alone(self):
        self.put(10)
        self.ours.return_value = False
        self.assertEqual(self.turn(VK_LEFT), 9)
        self.ours.return_value, self.word.return_value = True, "letter"
        self.assertEqual(self.turn(VK_LEFT), 8)

    def test_the_hook_still_sees_the_keys_of_this_program(self):
        """Its own windows, such as the stats, can be in front while somebody dictates."""
        while not self.actions.empty():
            self.actions.get()
        self.turn(VK_LEFT)
        self.assertEqual(self.actions.get(timeout=2), Action.OTHER)
        self.assertTrue(self.actions.empty(), "the keys that Natterpad adds count as its own")


if __name__ == "__main__":
    unittest.main()
