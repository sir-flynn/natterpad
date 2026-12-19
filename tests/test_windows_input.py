"""Real keys and a real text box. Needs a Windows desktop."""
import queue
import sys
import threading
import time
import unittest

if sys.platform != "win32":
    raise unittest.SkipTest("Windows only")

import tkinter
from types import SimpleNamespace

from vibekey.dictation import Dictation
from vibekey.recording import Recording
from vibekey.windows.focus import WindowsFocus, window_under_pointer
from vibekey.windows.key_filter import Action, KeyFilter
from vibekey.windows.keyboard_hook import KeyboardHook
from vibekey.windows.model import MODEL_REPOS
from vibekey.windows.phrase_watch import ClickFilter
from vibekey.windows.typer import Typer, _key, _send, _tap
from vibekey.windows.winapi import KEYEVENTF_KEYUP


class TerminalFocus(WindowsFocus):
    def clicks_move_cursor(self):
        return False


class TypingTest(unittest.TestCase):
    def setUp(self):
        self.root = tkinter.Tk()
        self.addCleanup(self.root.destroy)
        self.root.geometry("400x200+100+100")
        self.root.attributes("-topmost", True)
        self.box = tkinter.Text(self.root)
        self.box.pack()
        self.pump(0.5)
        self.root.focus_force()
        self.box.focus_force()
        self.pump(0.5)
        self.typer = Typer()

    def pump(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.root.update()
            time.sleep(0.01)

    def shown(self):
        self.pump(0.5)
        return self.box.get("1.0", "end-1c")

    def test_type_and_backspace(self):
        self.typer.type("Café costs £5, it's \"ok\" @home")
        self.assertEqual(self.shown(), "Café costs £5, it's \"ok\" @home")
        self.typer.backspace(5)
        self.typer.type("work")
        self.assertEqual(self.shown(), "Café costs £5, it's \"ok\" work")

    def test_edit_in_the_middle(self):
        self.typer.type("one too three")
        self.typer.move(-6)
        self.typer.backspace(2)
        self.typer.type("wo")
        self.typer.move(6)
        self.typer.type("!")
        self.assertEqual(self.shown(), "one two three!")
        self.assertEqual(self.typer._typed, "one two three!")

    def test_moving_with_shift_held_selects_nothing(self):
        self.typer.type("abcdef")
        _send([_key(0x10, 0x2A)])
        self.addCleanup(_send, [_key(0x10, 0x2A, KEYEVENTF_KEYUP)])
        self.typer.move(-3)
        self.typer.type("-")
        self.assertEqual(self.shown(), "abc-def")

    def test_held_ctrl_does_not_delete_words(self):
        self.typer.type("keep these words abc")
        self.assertEqual(self.shown(), "keep these words abc")
        _send([_key(0x11, 0x1D)])
        self.addCleanup(_send, [_key(0x11, 0x1D, KEYEVENTF_KEYUP)])
        self.pump(0.1)
        self.assertIsNotNone(WindowsFocus().last_activity())
        self.typer.backspace(3)
        self.assertEqual(self.shown(), "keep these words ")

    def test_long_text_keeps_its_order(self):
        text = " ".join(f"word{index}" for index in range(300))
        self.typer.type(text)
        self.assertEqual(self.shown(), text)

    def test_delete_word_sends_one_ctrl_backspace(self):
        pressed = []
        self.box.bind("<Control-BackSpace>", lambda event: pressed.append(event.keysym))
        self.typer.type("hello")
        self.typer.delete_word()
        self.pump(0.5)
        self.assertEqual(pressed, ["BackSpace"])

    def test_window_under_the_pointer(self):
        self.root.event_generate("<Motion>", warp=True, x=50, y=50)
        self.pump(0.3)
        self.assertEqual(window_under_pointer(), WindowsFocus().window())


    def test_phrase_waits_for_its_window(self):
        self.leave_and_return(WindowsFocus(), "Run the tests now ")

    def test_terminal_phrase_is_also_corrected(self):
        self.leave_and_return(TerminalFocus(), "Run the test now. ")

    def leave_and_return(self, focus, expected):
        other = tkinter.Toplevel(self.root)
        other_box = tkinter.Text(other)
        other_box.pack()
        self.pump(0.3)
        self.box.focus_force()
        self.pump(0.5)
        session = Dictation(queue.Queue(), self.typer, focus, lambda: None, 60.0)
        rec = Recording(lambda _feed: SimpleNamespace(close=lambda: None))
        self.addCleanup(rec.abort)
        rec.window = focus.window()
        session.add_words(rec, "run the tests")
        self.assertEqual(self.shown(), "Run the tests")
        other_box.focus_force()
        self.pump(0.5)
        self.assertNotEqual(focus.window(), rec.window)
        session.add_words(rec, "now")
        worker = threading.Thread(target=session.settle, args=(rec, "Run the test now."))
        worker.start()
        self.pump(1)
        self.assertEqual(self.shown(), "Run the tests")
        self.box.focus_force()
        self.pump(1.5)
        worker.join(timeout=5)
        self.assertEqual(self.shown(), expected)
        self.assertEqual(other_box.get("1.0", "end-1c"), "")


class ClickFilterTest(unittest.TestCase):
    def test_only_clicks_inside_the_window_in_use(self):
        clicks = ClickFilter()
        self.assertTrue(clicks.moves_cursor(True, "1", "1", 100.0))
        self.assertFalse(clicks.moves_cursor(True, "1", "2", 100.1), "a click that switches away")
        self.assertFalse(clicks.moves_cursor(False, "2", "2", 100.2))
        self.assertFalse(clicks.moves_cursor(True, "1", "1", 100.3), "the click that switches back")
        self.assertTrue(clicks.moves_cursor(True, "1", "1", 101.0))


class HookTest(unittest.TestCase):
    def test_f13_is_seen_and_injected_keys_are_not(self):
        seen, ignored = queue.Queue(), queue.Queue()
        KeyboardHook(KeyFilter(ignored.put, "F13", "F14")).start()
        KeyboardHook(KeyFilter(seen.put, "F13", "F14"), ignore_injected=False).start()
        _send(_tap(0x7C, 0x64))
        self.assertEqual([seen.get(timeout=2), seen.get(timeout=2)], [Action.PRESS, Action.RELEASE])
        self.assertTrue(ignored.empty())


class ModelNamesTest(unittest.TestCase):
    def test_short_names_still_map_to_repos(self):
        self.assertIn("tiny.en", MODEL_REPOS)
