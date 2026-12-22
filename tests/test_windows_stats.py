"""The stats window on a real Windows desktop."""
import json
import sys
import tempfile
import time
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

if sys.platform != "win32":
    raise unittest.SkipTest("Windows only")

import ctypes
from ctypes import wintypes

from PIL import ImageColor, ImageGrab

from natterpad import palette, stats
from natterpad.desktop import stats_screen
from natterpad.desktop.stats_image import HEIGHT, WEEK_COLUMNS, WIDTH
from natterpad.windows.stats_window import StatsWindow
from natterpad.windows.winapi import VK_ESCAPE, WM_KEYDOWN, user32

_SECONDS = 15
_TOPMOST, _KEEP_PLACE_AND_SIZE = -1, 3


class StatsWindowTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name, "stats.json")
        patcher = patch.object(stats_screen, "load", lambda: stats.load(self.path))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.window = StatsWindow()
        self.addCleanup(self.shut)

    def shut(self):
        if self.window.handle:
            self.window.close()
            self.wait(lambda: self.window.handle is None)

    def wait(self, ready):
        end = time.monotonic() + _SECONDS
        while not ready():
            self.assertLess(time.monotonic(), end, "it took too long")
            time.sleep(0.02)

    def open(self):
        before = self.window.handle
        self.window.open()
        self.wait(lambda: self.window.handle not in (None, before) and user32.IsWindowVisible(self.window.handle))
        user32.SetWindowPos(wintypes.HWND(self.window.handle), wintypes.HWND(_TOPMOST), 0, 0, 0, 0,
                            _KEEP_PLACE_AND_SIZE)  # nothing may cover it while its picture is taken
        return self.window.handle

    def expect(self, handle, **least):
        """Waits until each colour fills at least this part of the window."""
        wanted = {ImageColor.getrgb(getattr(palette, name)): part for name, part in least.items()}
        self.wait(lambda: all(self.colours(handle).get(colour, 0) > part for colour, part in wanted.items()))

    def colours(self, handle):
        area = wintypes.RECT()
        user32.GetWindowRect(handle, ctypes.byref(area))
        picture = ImageGrab.grab((area.left, area.top, area.right, area.bottom), all_screens=True).convert("RGB")
        return {colour: count / (picture.width * picture.height)
                for count, colour in picture.getcolors(picture.width * picture.height)}

    def test_shows_the_figures_and_closes_with_escape(self):
        days = {(date.today() - timedelta(days=ago)).isoformat(): {"typed": 900, "characters": 4500, "seconds": 300}
                for ago in range(5)}
        self.path.write_text(json.dumps({"days": days, "hours": [0] * 9 + [4500] + [0] * 14}))
        handle = self.open()
        self.expect(handle, POND=0.1, REED=0.3, STRIPE=0.005)
        user32.PostMessageW(handle, WM_KEYDOWN, VK_ESCAPE, 0)
        self.wait(lambda: self.window.handle is None)
        self.assertFalse(user32.IsWindow(handle))

    def test_pointing_at_a_bar_shows_its_details(self):
        today = {date.today().isoformat(): {"typed": 900, "characters": 4500, "seconds": 300}}
        self.path.write_text(json.dumps({"days": today, "hours": [900] + [0] * 23}))
        handle = self.open()
        self.expect(handle, POND=0.1)
        area = wintypes.RECT()
        user32.GetClientRect(handle, ctypes.byref(area))
        left, top, right, bottom = WEEK_COLUMNS[-1]
        point = wintypes.POINT(round((left + right) / 2 * area.right / WIDTH),
                               round((top + bottom) / 2 * area.bottom / HEIGHT))
        user32.ClientToScreen(handle, ctypes.byref(point))
        user32.SetCursorPos(point.x, point.y)
        self.expect(handle, THROAT=0.03)
        user32.SetCursorPos(0, 0)
        self.wait(lambda: self.colours(handle).get(ImageColor.getrgb(palette.THROAT), 0) < 0.02)

    def test_opening_it_again_replaces_it(self):
        first = self.open()
        second = self.open()
        self.wait(lambda: not user32.IsWindow(first))
        self.assertTrue(user32.IsWindow(second))

    def test_a_damaged_file_still_opens_a_window(self):
        self.path.write_text("{")
        self.expect(self.open(), POND=0.5)
