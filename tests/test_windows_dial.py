"""The dial's arrow keys in a real text box, next to the keyboard hook."""
import queue
import sys
import time
import unittest
from unittest import mock

if sys.platform != "win32":
    raise unittest.SkipTest("Windows only")

import tkinter

from natterpad import settings_watch
from natterpad.desktop.actions import Action
from natterpad.dictation import Dictation
from natterpad.sessions import Sessions
from natterpad.windows import dial, typer
from natterpad.windows.focus import WindowsFocus
from natterpad.windows.key_filter import KeyFilter
from natterpad.windows.keyboard_hook import KeyboardHook
from natterpad.windows.winapi import VK_LEFT, VK_RIGHT

_TEXT = "one two three four"
_REALLY_IN_FRONT = dial._own_window_in_front


class DialTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.actions = queue.Queue()
        KeyboardHook(KeyFilter(cls.actions.put, "F13", "F14", lambda: False)).start()
        cls.ours = mock.patch.object(dial, "_is_keypad", return_value=True).start()  # sent keys have no device
        cls.own = mock.patch.object(dial, "_own_window_in_front", return_value=False).start()
        cls.word = mock.patch.object(settings_watch, "get", return_value="word").start()
        mock.patch.object(dial, "get", cls.word).start()
        cls.addClassCleanup(mock.patch.stopall)
        live = Dictation(queue.Queue(), typer.Typer(), WindowsFocus(), lambda: None, 10.0)
        cls.typing, sessions = live._typing, Sessions(live)
        dial.Dial(lambda send: sessions.between_keys(send, 0.1)).start()
        time.sleep(1.5)  # it looks at the setting once a second

    def setUp(self):
        self.root = tkinter.Tk()
        self.addCleanup(self.root.destroy)
        self.root.geometry("400x200+100+100")
        self.root.attributes("-topmost", True)
        self.box = tkinter.Text(self.root)
        self.keys = []
        self.box.bind("<Key>", lambda event: self.keys.append((event.keysym, event.state & 4)))
        self.box.pack()
        self.box.insert("1.0", _TEXT)
        self.pump(0.5)
        self.root.focus_force()
        self.box.focus_force()
        self.pump(0.5)
        self.ours.return_value = True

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
        # Not from 9, where Ctrl with the arrow skips a word in Tk. From 6, this fails if the letter isn't undone.
        for start, end in (10, 8), (8, 4), (7, 4), (6, 4):
            with self.subTest(start=start):
                self.put(start)
                self.assertEqual(self.turn(VK_LEFT), end, self.keys)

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
        self.ours.return_value = True
        self.word.return_value = "letter"
        self.pump(1.5)
        self.assertEqual(self.turn(VK_LEFT), 8)
        self.word.return_value = "word"
        self.pump(1.5)
        self.assertEqual(self.turn(VK_LEFT), 4)

    def test_fast_clicks_all_count(self):
        self.put(len(_TEXT))
        with mock.patch.object(typer, "OWN_KEYS", 0):
            typer._send(typer._arrow(VK_LEFT) * 3)
        self.pump(0.5)
        self.assertEqual(self.box.index("insert"), "1.4")

    def test_a_click_that_comes_during_the_wait_counts_too(self):
        self.put(len(_TEXT))
        with mock.patch.object(typer, "OWN_KEYS", 0):
            click = typer._arrow(VK_LEFT)
        with self.typing:
            typer._send(click)
            time.sleep(0.03)
            typer._send(click)
            time.sleep(0.03)
        self.pump(0.5)
        self.assertEqual(self.box.index("insert"), "1.8")

    def test_nothing_lands_in_the_middle_of_typing(self):
        self.put(10)
        with self.typing:
            self.assertEqual(self.turn(VK_LEFT), 9)

    def test_the_talk_key_works_while_a_window_of_this_program_is_in_front(self):
        """Such as the stats."""
        self.own.side_effect = _REALLY_IN_FRONT
        self.addCleanup(setattr, self.own, "side_effect", None)
        front = tkinter.Toplevel(self.root)
        front.focus_force()
        self.pump(0.5)
        while not self.actions.empty():
            self.actions.get()
        self.turn(VK_LEFT)
        self.assertEqual(self.actions.get(timeout=2), Action.OTHER)
        self.assertTrue(self.actions.empty())


if __name__ == "__main__":
    unittest.main()
