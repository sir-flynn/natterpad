"""A real window. Needs a Windows desktop."""
import ctypes
import os
import sys
import time
import unittest
from ctypes import wintypes
from pathlib import Path
from unittest import mock

if sys.platform != "win32":
    raise unittest.SkipTest("Windows only")

import tkinter

from PIL import ImageColor, ImageGrab

from natterpad.battery import Battery, ask
from natterpad.changes import mark_changes
from natterpad.palette import POND, STRIPE, THROAT, TOAD
from natterpad.popup import View, card, celebration, fade, plain
from natterpad.windows import motion
from natterpad.windows.keypad_link import exchange
from natterpad.windows.popup import LayeredPopup
from natterpad.windows.popup_image import draw_popup
from natterpad.windows.winapi import user32


class LayeredPopupTest(unittest.TestCase):
    def setUp(self):
        self.root = tkinter.Tk()
        self.addCleanup(self.root.destroy)
        self.root.focus_force()
        self.popup = LayeredPopup()
        self.addCleanup(self.popup.hide)
        self.pump(0.5)

    def pump(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.root.update()
            time.sleep(0.01)

    def visible(self):
        return bool(user32.IsWindowVisible(wintypes.HWND(self.popup.handle)))

    def area(self):
        area = wintypes.RECT()
        user32.GetWindowRect(wintypes.HWND(self.popup.handle), ctypes.byref(area))
        return area

    def test_never_takes_the_focus_or_clicks(self):
        before = user32.GetForegroundWindow()
        self.popup.battery = Battery(60, False)
        self.popup.show(View((card(mark_changes("tell Sam", "Tell Sam.")), ()), listening=True))
        self.pump(0.5)
        self.assertTrue(self.visible())
        self.assertEqual(user32.GetForegroundWindow(), before)
        area = self.area()
        self.assertGreater(area.right - area.left, 300)
        middle = wintypes.POINT((area.left + area.right) // 2, (area.top + area.bottom) // 2)
        self.assertNotEqual(user32.WindowFromPoint(middle), self.popup.handle)
        picture = ImageGrab.grab((area.left, area.top, area.right, area.bottom), include_layered_windows=True)
        colours = {colour for _, colour in picture.convert("RGB").getcolors(1 << 20)}
        self.assertTrue({ImageColor.getrgb(colour) for colour in (POND, TOAD, THROAT, STRIPE)} <= colours)

    def test_see_through_unless_the_user_is_speaking(self):
        font = str(Path(os.environ["SystemRoot"], "Fonts", "segoeui.ttf"))
        for listening, solid in ((True, 255), (False, 204)):
            picture = draw_popup(View((plain("Hello"),), listening), None, font, 1)
            self.assertEqual(picture.getpixel((picture.width - 60, picture.height // 2))[3], solid)
        gone = draw_popup(View((fade(plain("a b Hello"), 0),)), None, font, 1)
        self.assertNotIn(ImageColor.getrgb(THROAT), {colour[:3] for _, colour in
                                                     gone.crop((90, 0, *gone.size)).getcolors(1 << 20)})

    def test_hops_and_lands(self):
        patcher = mock.patch.object(motion, "_wanted", return_value=True)  # a server has animations turned off
        patcher.start()
        self.addCleanup(patcher.stop)
        self.popup.show(View((plain("Hello"),)))
        self.pump(0.5)
        settled = self.area().top
        self.popup.show(celebration("Hello"))
        tops = []
        end = time.monotonic() + 1.4
        while time.monotonic() < end:
            self.pump(0.01)
            tops.append(self.area().top)
        self.assertLess(min(tops), settled - 10)
        self.assertEqual(tops[-1], settled)

    def test_rises_into_place_and_moves_with_the_voice(self):
        view = View((plain("Hello"),), listening=True)
        self.popup.show(view)
        self.pump(0.6)
        settled = self.area()
        self.assertEqual(self.popup._arriving.progress, 1)
        for level in (3, 5, 0):
            self.popup.hear(level)
            self.pump(0.1)
        self.assertTrue(self.visible())
        now = self.area()
        self.assertEqual((now.left, now.top, now.bottom), (settled.left, settled.top, settled.bottom))

    def test_hides_by_itself_or_when_told(self):
        self.popup.show(View((plain("Hello"),), seconds=0.3))
        self.pump(0.2)
        self.assertTrue(self.visible())
        self.pump(0.6)
        self.assertFalse(self.visible())
        self.popup.show(View((plain("Hello"),)))
        self.pump(0.5)
        self.assertTrue(self.visible())
        self.popup.hide()
        self.pump(0.3)
        self.assertFalse(self.visible())

    def test_no_battery_level_without_a_keypad(self):
        self.assertIsNone(ask(exchange))


if __name__ == "__main__":
    unittest.main()
