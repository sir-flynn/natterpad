"""Typing into a program that fetches several key presses before it reads any, as Notepad does in Windows 11."""
import ctypes
import itertools
import sys
import threading
import time
import unittest
from pathlib import PureWindowsPath

if sys.platform != "win32":
    raise unittest.SkipTest("Windows only")

from ctypes import wintypes
from unittest import mock

from natterpad.windows import focus, strokes, typer
from natterpad.windows.typer import Typer, _key, _send, _tap
from natterpad.windows.winapi import (
    KEYEVENTF_KEYUP, LRESULT, WM_KEYDOWN, WM_KEYUP, WNDCLASSW, kernel32, user32,
)

_WM_CHAR = 0x0102
_PM_REMOVE = 1
_CAPS_LOCK = 0x14, 0x3A
_CTRL = 0x11, 0x1D
_TOPMOST = 0x00000008
_VISIBLE_WINDOW = 0x10CF0000
_WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
user32.DefWindowProcW.restype = LRESULT
user32.DefWindowProcW.argtypes = wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM


class HoardingWindow:
    """Fetches all the key presses there are, then reads them, then is busy for a while."""
    _numbers = itertools.count()  # a class name that is used again would keep the code of the window before

    def __init__(self, busy):
        self._busy = busy
        self._heard = []
        self._opened = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        self._opened.wait(5)

    @staticmethod
    def create(kind):
        window = user32.CreateWindowExW(_TOPMOST, kind, "test", _VISIBLE_WINDOW, 50, 50, 400, 200, None, None, None,
                                        None)
        user32.SetForegroundWindow(window)
        return window

    def text(self):
        """What has arrived, once nothing more does."""
        before = None
        while before != len(self._heard):
            before = len(self._heard)
            time.sleep(0.5)
        return "".join(self._heard)

    def close(self):
        self._busy = None
        self._thread.join(5)

    def _on_message(self, window, message, first, second):
        if message == _WM_CHAR:
            self._heard.append(chr(first))
            return 0
        return user32.DefWindowProcW(window, message, first, second)

    def _run(self):
        procedure = _WNDPROC(self._on_message)
        kind = WNDCLASSW(lpfnWndProc=ctypes.cast(procedure, ctypes.c_void_p),
                         lpszClassName=f"Hoarding{next(self._numbers)}", hInstance=kernel32.GetModuleHandleW(None))
        user32.RegisterClassW(ctypes.byref(kind))
        self.window = self.create(kind.lpszClassName)
        self._opened.set()
        message = wintypes.MSG()
        while self._busy is not None:
            keys = []
            while user32.PeekMessageW(ctypes.byref(message), None, 0, 0, _PM_REMOVE):
                if message.message in (WM_KEYDOWN, WM_KEYUP):
                    keys.append(wintypes.MSG.from_buffer_copy(message))
                else:
                    user32.DispatchMessageW(ctypes.byref(message))
            for key in keys:
                user32.TranslateMessage(ctypes.byref(key))
                user32.DispatchMessageW(ctypes.byref(key))
            time.sleep(self._busy or 0)
        user32.DestroyWindow(self.window)


class HoardingWindowTest(unittest.TestCase):
    def open(self, busy):
        window = HoardingWindow(busy)
        self.addCleanup(window.close)
        time.sleep(0.5)
        self.assertEqual(user32.GetForegroundWindow(), window.window, "the test window is not in front")
        return window

    def test_every_character_arrives(self):
        text = "testing 1, 2. hello, it's all right; the café's ½ price at 5-ish. "
        for busy in 0.001, 0.015, 0.05:
            with self.subTest(busy=busy):
                window = self.open(busy)
                Typer().type(text)
                self.assertEqual(window.text(), text)
                window.close()

    def test_new_lines_keep_their_place(self):
        window, keys = self.open(0.015), Typer()
        keys.type("hi jo½,")
        keys.new_line()
        keys.new_line()
        keys.type("it is done")
        self.assertEqual(window.text(), "hi jo½,\r\rit is done")

    def test_a_new_line_waits_for_a_held_key(self):
        window = self.open(0.001)
        self.addCleanup(_send, [_key(*_CTRL, KEYEVENTF_KEYUP)])
        _send([_key(*_CTRL)])
        time.sleep(0.1)
        self.assertFalse(Typer().new_line())
        self.assertEqual(window.text(), "")

    def test_an_email_window_is_known_by_its_program_and_title(self):
        window = self.open(0.001)
        self.assertEqual(focus._program(window.window).casefold(), PureWindowsPath(sys.executable).stem.casefold())
        user32.SetWindowTextW(window.window, "Inbox - sam@example.com - Gmail - Google Chrome")
        self.assertFalse(focus.WindowsFocus().in_email(), "Python is no browser")
        with mock.patch.object(focus, "_program", return_value="chrome"):
            self.assertTrue(focus.WindowsFocus().in_email())

    def test_capitals_come_out_small_at_worst(self):
        window = self.open(0.015)
        Typer().type("Hello NASA and Café ")
        self.assertEqual(window.text().lower(), "hello nasa and café ")

    def test_caps_lock_changes_nothing(self):
        own = HoardingWindow.create("STATIC")  # Windows then keeps this thread's own idea of which keys are down
        self.addCleanup(user32.DestroyWindow, own)
        user32.PeekMessageW(ctypes.byref(wintypes.MSG()), None, 0, 0, _PM_REMOVE)
        window = self.open(0.001)
        self.assertTrue(strokes.keys_for("a"))
        _send(_tap(*_CAPS_LOCK))
        self.addCleanup(_send, _tap(*_CAPS_LOCK))
        time.sleep(0.3)
        self.assertFalse(strokes.keys_for("a"), "its state was read once and kept")
        Typer().type("quite calm. ")
        self.assertEqual(window.text(), "quite calm. ")

    def test_a_key_pressed_meanwhile_makes_no_shortcut(self):
        self.open(0.001)
        self.addCleanup(_send, [_key(*_CTRL, KEYEVENTF_KEYUP)])
        with mock.patch.object(typer, "wait_until_read", lambda: (_send([_key(*_CTRL)]), time.sleep(0.05))):
            with mock.patch.object(typer, "_tap", wraps=_tap) as taps:
                Typer().type("a½bc")
        self.assertEqual([bool(call.kwargs) for call in taps.call_args_list], [False, True, True, True])

    def test_the_rest_of_a_word_stays_out_of_another_window(self):
        first, others = self.open(0.001), []

        def switch():
            others.append(self.open(0.001))
        with mock.patch.object(typer, "wait_until_read", switch):
            self.assertEqual(Typer().type("ab½d"), 2)
        self.assertEqual((first.text(), others[0].text()), ("ab", ""))

    def test_letters_have_their_own_keys(self):
        self.open(0.001)
        keys = strokes.keys_for("abc xyz H é")
        self.assertEqual(set(keys), set("abc xyz H"))
        self.assertEqual((keys["a"].vk, keys["a"].shift), (ord("A"), False))
        self.assertEqual((keys["H"].vk, keys["H"].shift), (ord("H"), True))


if __name__ == "__main__":
    unittest.main()
