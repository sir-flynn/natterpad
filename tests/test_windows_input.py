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

from natterpad.desktop.actions import Action
from natterpad.desktop.model import MODEL_REPOS
from natterpad.dictation import Dictation
from natterpad.recording import Recording
from natterpad.windows.focus import MousePointer, WindowsFocus
from natterpad.windows.key_filter import KeyFilter
from natterpad.windows.keyboard_hook import KeyboardHook
from natterpad.windows.typer import Typer, _key, _send, _tap
from natterpad.windows.winapi import KEYEVENTF_KEYUP, user32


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
        self.assertEqual(MousePointer().window(), WindowsFocus().window())


    def test_enter_waits_for_shift(self):
        self.typer.type("sent")
        _send([_key(0x10, 0x2A)])
        self.pump(0.2)
        self.assertFalse(self.typer.enter())
        _send([_key(0x10, 0x2A, KEYEVENTF_KEYUP)])
        self.pump(0.2)
        self.assertTrue(self.typer.enter())
        self.pump(0.3)
        self.assertEqual(self.box.get("1.0", "end-1c"), "sent\n")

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
        worker = threading.Thread(target=session.settle, args=(rec, "Run the test now.", lambda: None))
        worker.start()
        self.pump(1)
        self.assertEqual(self.shown(), "Run the tests")
        self.box.focus_force()
        self.pump(1.5)
        worker.join(timeout=5)
        self.assertEqual(self.shown(), expected)
        self.assertEqual(other_box.get("1.0", "end-1c"), "")


class HookTest(unittest.TestCase):
    def test_keys_from_other_programs_are_seen_and_our_own_are_not(self):
        """Ulanzi Studio may send the keypad's keys itself while it is open."""
        seen = queue.Queue()
        KeyboardHook(KeyFilter(seen.put, "F13", "F14", lambda: False)).start()
        _send(_tap(0x7C, 0x64))
        theirs = _tap(0x7C, 0x64)
        for event in theirs:
            event.union.ki.dwExtraInfo = 0
        _send([theirs[0]])
        self.assertEqual(seen.get(timeout=2), Action.PRESS)
        self.assertTrue(seen.empty(), "our own F13 was ignored")
        _send([theirs[1]])
        self.assertEqual(seen.get(timeout=2), Action.RELEASE)

    def test_a_held_key_is_one_press_and_one_release(self):
        """Windows itself never sees the key as down, as Natterpad keeps it from the window."""
        seen = queue.Queue()
        KeyboardHook(KeyFilter(seen.put, "F13", "F14", lambda: False)).start()
        down, up = _tap(0x7C, 0x64)
        down.union.ki.dwExtraInfo = up.union.ki.dwExtraInfo = 0
        for _repeat in range(10):
            _send([down])
            time.sleep(0.05)
        _send([up])
        time.sleep(0.2)
        self.assertEqual([action for action in seen.queue if action is not Action.STILL_HELD],
                         [Action.PRESS, Action.RELEASE])

    def test_says_when_windows_had_removed_the_hook(self):
        hook = KeyboardHook(KeyFilter(lambda _action: None, "F13", "F14", lambda: False))
        hook._install()
        with self.assertNoLogs("natterpad.windows.keyboard_hook"):
            hook._install()
        user32.UnhookWindowsHookEx(hook._hook)
        with self.assertLogs("natterpad.windows.keyboard_hook", "WARNING"):
            hook._install()
        user32.UnhookWindowsHookEx(hook._hook)


class ModelNamesTest(unittest.TestCase):
    def test_short_names_still_map_to_repos(self):
        self.assertIn("tiny.en", MODEL_REPOS)
