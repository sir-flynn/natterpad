"""The stats window on a real Windows desktop."""
import json
import os
import sys
import tempfile
import time
import unittest
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

if sys.platform != "win32":
    raise unittest.SkipTest("Windows only")

import ctypes
from ctypes import wintypes

from PIL import ImageColor, ImageGrab

from natterpad import names, palette, settings, stats, suggestions
from natterpad.desktop import stats_screen, stats_watch, typing_speed
from natterpad.desktop.clicks import HEIGHT, WIDTH, Page
from natterpad.desktop.pages import draw_page
from natterpad.desktop.stats_image import WEEK_COLUMNS
from natterpad.live_count import LiveCount, with_live
from natterpad.windows import stats_hover, stats_view
from natterpad.windows.stats_window import StatsWindow, _fonts
from natterpad.windows.winapi import (
    VK_BACK, VK_ESCAPE, VK_NUMPAD0, VK_RETURN, WM_KEYDOWN, WM_LBUTTONDOWN, WM_MOUSEMOVE, user32,
)

_SECONDS = 15
_GDI_OBJECTS = 0
_TOPMOST, _KEEP_PLACE_AND_SIZE = -1, 3


class StatsWindowTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.live = Path(folder.name, "talking.json")
        self.path, self.settings = Path(folder.name, "stats.json"), Path(folder.name, "settings.json")
        for module, name, stand_in in ((stats_screen, "load", lambda: stats.load(self.path)),
                                       (typing_speed, "stats", SimpleNamespace(
                                           load=lambda: stats.load(self.path),
                                           remember_wpm=lambda wpm: stats.remember_wpm(wpm, self.path))),
                                       (stats_watch, "STATS_FILE", self.path),
                                       (stats_watch, "LIVE_FILE", self.live),
                                       (stats_screen, "with_live",
                                        lambda data, now: with_live(data, now, self.live)),
                                       (stats_watch, "settings_file", lambda: self.settings),
                                       (settings, "settings_file", lambda: self.settings)):
            patcher = patch.object(module, name, stand_in)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch.object(stats_view.user32, "SetWindowTextW", wraps=user32.SetWindowTextW)
        self.set_text = patcher.start()
        self.addCleanup(patcher.stop)
        self.window = StatsWindow(lambda _what: None)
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

    def open(self, page=Page.STATS):
        before = self.window.handle
        self.window.open(page)
        self.wait(lambda: self.window.handle not in (None, before) and user32.IsWindowVisible(self.window.handle))
        user32.SetWindowPos(wintypes.HWND(self.window.handle), wintypes.HWND(_TOPMOST), 0, 0, 0, 0,
                            _KEEP_PLACE_AND_SIZE)  # nothing may cover it while its picture is taken
        return self.window.handle

    def expect(self, handle, **least):
        """Waits until each colour fills at least this part of the window."""
        wanted = {ImageColor.getrgb(getattr(palette, name)): part for name, part in least.items()}
        self.wait(lambda: all(self.colours(handle).get(colour, 0) > part for colour, part in wanted.items()))

    def middle(self, handle, part):
        """Where the middle of this part of the picture is in the window."""
        area = wintypes.RECT()
        user32.GetClientRect(handle, ctypes.byref(area))
        left, top, right, bottom = part
        return round((left + right) / 2 * area.right / WIDTH), round((top + bottom) / 2 * area.bottom / HEIGHT)

    def point_at_today(self, handle):
        """Moves the real pointer, as Windows says at once that it left if only a message says that it came."""
        point = wintypes.POINT(*self.middle(handle, WEEK_COLUMNS[-1]))
        user32.ClientToScreen(handle, ctypes.byref(point))
        self.addCleanup(user32.SetCursorPos, 0, 0)
        user32.SetCursorPos(point.x, point.y)

    def colours(self, handle):
        area = wintypes.RECT()
        user32.GetWindowRect(handle, ctypes.byref(area))
        picture = ImageGrab.grab((area.left, area.top, area.right, area.bottom), all_screens=True,
                                 include_layered_windows=True).convert("RGB")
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
        self.point_at_today(handle)
        self.expect(handle, THROAT=0.03)
        user32.SetCursorPos(0, 0)
        self.wait(lambda: self.colours(handle).get(ImageColor.getrgb(palette.THROAT), 0) < 0.02)

    def test_details_that_cannot_be_drawn_leave_the_window_open(self):
        today = {date.today().isoformat(): {"typed": 900}}
        self.path.write_text(json.dumps({"days": today, "hours": [900] + [0] * 23}))
        handle = self.open()
        x, y = self.middle(handle, WEEK_COLUMNS[-1])
        with patch.object(stats_hover, "paint_layer", side_effect=OSError("not drawn")), \
                self.assertLogs(level="WARNING"):
            user32.PostMessageW(handle, WM_MOUSEMOVE, 0, y << 16 | x)
            time.sleep(1)
        self.assertTrue(user32.IsWindow(handle))

    def record(self, words=900):
        stats.record_phrase("word " * words, 300.0, words, 0, 0, path=self.path)

    def text(self):
        """What screen readers were last given. Wine doesn't keep the text of a picture, so it can't be asked for."""
        return self.set_text.call_args.args[1]

    def place(self, handle):
        area = wintypes.RECT()
        user32.GetWindowRect(handle, ctypes.byref(area))
        return area.left, area.top, area.right, area.bottom

    def test_a_phrase_appears_while_it_is_open(self):
        handle = self.open()
        self.assertIn("No stats yet", self.text())
        place, focused = self.place(handle), user32.GetForegroundWindow()
        self.record()
        self.wait(lambda: "900 words" in self.text())
        self.expect(handle, REED=0.3, STRIPE=0.005)
        self.assertEqual((self.place(handle), user32.GetForegroundWindow()), (place, focused))

    def test_the_details_under_a_resting_pointer_are_renewed(self):
        self.record()
        handle = self.open()
        self.expect(handle, POND=0.1)
        with patch.object(stats_hover, "paint_layer", wraps=stats_hover.paint_layer) as paint:
            self.point_at_today(handle)
            self.wait(lambda: paint.call_count == 1)
            self.record()
            self.wait(lambda: paint.call_count == 2)
        (_, before, corner), (_, after, new_corner) = (call.args for call in paint.call_args_list)
        self.assertNotEqual(before.tobytes(), after.tobytes())
        self.assertEqual((corner.x, corner.y), (new_corner.x, new_corner.y))

    def click(self, handle, action, page):
        area = next(click.area for click in draw_page(page, _fonts(), 1.0).clicks if click.action == action)
        x, y = self.middle(handle, area)
        user32.PostMessageW(handle, WM_LBUTTONDOWN, 0, y << 16 | x)

    def test_a_setting_is_changed_with_two_clicks(self):
        handle = self.open()
        self.wait(lambda: self.set_text.called)
        self.click(handle, ("page", "settings"), Page.STATS)
        self.wait(lambda: "Dial moves by: Word" in self.text())
        self.click(handle, ("set", "dial", "letter"), Page.SETTINGS)
        self.wait(lambda: "Dial moves by: Letter" in self.text())
        self.assertEqual(json.loads(self.settings.read_text()), {"dial": "letter"})
        self.assertEqual(self.window.handle, handle)

    def test_a_suggested_name_is_only_used_after_a_click(self):
        folder = {"APPDATA": str(self.path.parent)}
        with patch.dict(os.environ, folder):
            for name, heard in (("scOS", "es cos"), ("git push", "git pull")):
                suggestions.suggest(name, heard)
            handle = self.open(Page.NAMES)
            self.wait(lambda: "When Natterpad hears “es cos” type “scOS”?" in self.text())
            for key in (VK_RETURN, VK_BACK, 0x20, 0x59):
                user32.PostMessageW(handle, WM_KEYDOWN, key, 0)
            time.sleep(1)
            self.assertFalse(names.names_file().exists(), "no key says yes")
            yes = ("suggestion", suggestions.waiting()[0].id, "yes")
            x, y = self.middle(handle, next(click.area for click in draw_page(Page.NAMES, _fonts(), 1.0).clicks
                                            if click.action == yes))
            for _ in range(3):
                user32.PostMessageW(handle, WM_LBUTTONDOWN, 0, y << 16 | x)
            self.wait(lambda: "is typed as scOS" in self.text())
            user32.PostMessageW(handle, WM_LBUTTONDOWN, 0, y << 16 | x)
            time.sleep(1)
            self.assertEqual([entry.name for entry in names.read() if entry.heard], ["scOS"])
            self.shut()

    def test_a_typing_speed_is_typed(self):
        self.record()
        handle = self.open()
        self.click(handle, ("page", "settings"), Page.STATS)
        self.wait(lambda: "Dial moves by" in self.text())
        self.click(handle, ("ask", "typing"), Page.SETTINGS)
        for key in (0x39, VK_ESCAPE):
            user32.PostMessageW(handle, WM_KEYDOWN, key, 0)
        self.click(handle, ("ask", "typing"), Page.SETTINGS)
        for key in (0x36, 0x39, VK_BACK, VK_NUMPAD0 + 8, VK_RETURN):
            user32.PostMessageW(handle, WM_KEYDOWN, key, 0)
        self.wait(lambda: "My own typing speed: 68 wpm" in self.text())
        self.assertEqual(stats.load(self.path)["wpm"], 68)
        self.assertEqual(self.window.handle, handle, "Escape closed only the field")

    def test_the_words_go_up_while_somebody_talks(self):
        self.record(1000)
        self.open()
        LiveCount(self.live).update("phrase", "word " * 234, 60.0, 60.0)
        self.wait(lambda: "1,234" in self.text())

    def test_updates_leave_no_bitmaps_behind(self):
        self.record()
        handle = self.open()
        self.expect(handle, POND=0.1)
        process = ctypes.windll.kernel32.GetCurrentProcess
        process.restype = wintypes.HANDLE
        counts = []
        for words in range(1, 7):
            before = self.text()
            self.record(words)
            self.wait(lambda before=before: self.text() != before)
            time.sleep(0.1)
            counts.append(user32.GetGuiResources(wintypes.HANDLE(process()), _GDI_OBJECTS))
        self.assertLessEqual(counts[-1], counts[0], counts)

    def test_a_picture_that_cannot_be_shown_leaves_the_last_one(self):
        self.record()
        handle = self.open()
        before = self.text()
        with patch.object(stats_view, "create_bitmap", side_effect=OSError("private words")), \
                self.assertLogs(level="WARNING") as logs:
            self.record()
            self.wait(lambda: logs.output)
        self.assertNotIn("private", logs.output[0])
        self.assertEqual(self.text(), before)
        self.expect(handle, REED=0.3, STRIPE=0.005)

    def test_closing_it_ends_the_watching(self):
        with patch.object(stats_watch, "saved_state", wraps=stats_watch.saved_state) as look:
            self.open()
            self.wait(lambda: look.call_count > 2)
            self.shut()
            looks = look.call_count
            self.record()
            time.sleep(1)
            self.assertEqual(look.call_count, looks)

    def test_opening_it_again_replaces_it(self):
        first = self.open()
        second = self.open()
        self.wait(lambda: not user32.IsWindow(first))
        self.assertTrue(user32.IsWindow(second))

    def test_a_damaged_file_still_opens_a_window(self):
        self.path.write_text("{")
        self.expect(self.open(), POND=0.5)
