"""Real keys and a real text box. Needs a Windows desktop."""
import queue
import sys
import time
import unittest

if sys.platform != "win32":
    raise unittest.SkipTest("Windows only")

import tkinter

from vibekey.windows.key_filter import VK_F13, Action, KeyFilter
from vibekey.windows.keyboard_hook import KeyboardHook
from vibekey.windows.model import MODEL_REPOS
from vibekey.windows.typer import Typer, _send, _tap
from vibekey.windows.window import focused_window, window_under_pointer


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
        self.assertEqual(window_under_pointer(), focused_window())


class HookTest(unittest.TestCase):
    def test_f13_is_seen_and_injected_keys_are_not(self):
        seen, ignored = queue.Queue(), queue.Queue()
        KeyboardHook(KeyFilter(ignored.put)).start()
        KeyboardHook(KeyFilter(seen.put), ignore_injected=False).start()
        _send(_tap(VK_F13, 0x64))
        self.assertEqual([seen.get(timeout=2), seen.get(timeout=2)], [Action.PRESS, Action.RELEASE])
        self.assertTrue(ignored.empty())


class ModelNamesTest(unittest.TestCase):
    def test_short_names_still_map_to_repos(self):
        self.assertIn("tiny.en", MODEL_REPOS)
