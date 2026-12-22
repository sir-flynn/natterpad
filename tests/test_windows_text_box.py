"""Text put straight into a text box, as is done for Notepad in Windows 11."""
import ctypes
import sys
import threading
import time
import unittest

if sys.platform != "win32":
    raise unittest.SkipTest("Windows only")

from ctypes import wintypes
from unittest import mock

from natterpad.windows import text_box, typer
from natterpad.windows.focus import focused_control
from natterpad.windows.typer import Typer
from natterpad.windows.winapi import EM_SETSEL, ES_READONLY, WM_CLOSE, user32

_WM_GETTEXT = 0x000D
_TOPMOST = 0x00000008
_VISIBLE_WINDOW = 0x10CF0000


class TextBoxTest(unittest.TestCase):
    def open(self, style=0):
        """An ordinary text box that stands in for Notepad's."""
        opened, self.box = threading.Event(), None

        def run():
            self.box = user32.CreateWindowExW(_TOPMOST, "EDIT", "", _VISIBLE_WINDOW | style, 50, 50, 400, 200, None,
                                              None, None, None)
            user32.SetForegroundWindow(self.box)
            user32.SetFocus(wintypes.HWND(self.box))
            opened.set()
            message = wintypes.MSG()
            while user32.IsWindow(self.box) and user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(message))
                user32.DispatchMessageW(ctypes.byref(message))
        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        opened.wait(5)
        self.addCleanup(thread.join, 5)
        self.addCleanup(user32.PostMessageW, self.box, WM_CLOSE, 0, 0)
        patcher = mock.patch.object(text_box, "_CLASS", "Edit")
        patcher.start()
        self.addCleanup(patcher.stop)
        time.sleep(0.5)
        self.assertEqual(focused_control(), self.box, "the test window is not in front")

    def text(self):
        held = ctypes.create_unicode_buffer(200)
        user32.SendMessageW(self.box, _WM_GETTEXT, len(held), ctypes.addressof(held))
        return held.value

    def test_text_goes_in_at_the_cursor_without_any_keys(self):
        self.open()
        with mock.patch.object(typer, "_send", self.fail):
            Typer().type("Café at NASA! ")
            Typer().type("(½ price)")
            user32.SendMessageW(self.box, EM_SETSEL, 4, 4)
            Typer().backspace(3)
            Typer().type("ity")
        self.assertEqual(self.text(), "City at NASA! (½ price)")

    def test_a_box_that_can_not_be_changed_gets_keys(self):
        self.open(ES_READONLY)
        self.assertFalse(text_box.is_text_box(self.box))


if __name__ == "__main__":
    unittest.main()
