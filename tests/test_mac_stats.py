"""The stats window on a real Mac."""
import json
import sys
import tempfile
import time
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

if sys.platform != "darwin":
    raise unittest.SkipTest("Mac only")

from AppKit import NSEvent, NSEventTypeKeyDown, NSEventTypeLeftMouseDown, NSEventTypeMouseMoved, NSMakeRect
from PIL import ImageFont

from natterpad import settings, stats
from natterpad.desktop import stats_screen, stats_watch, typing_speed
from natterpad.desktop.clicks import HEIGHT, WIDTH, Page
from natterpad.desktop.pages import draw_page
from natterpad.desktop.stats_image import WEEK_COLUMNS
from natterpad.live_count import LiveCount, with_live
from natterpad.macos import stats_view, stats_window
from natterpad.macos.stats_window import FONTS, StatsWindow
from tests.mac_desktop import pump

_SECONDS = 15
_REAL_SHRUNK = stats_window._shrunk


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

        self.shrink(1.0)  # whatever the screen of this Mac is like

    def shrink(self, shrunk):
        patcher = patch.object(stats_window, "_shrunk", lambda _window, _screen: shrunk)
        patcher.start()
        self.addCleanup(patcher.stop)

    def record(self, words):
        stats.record_phrase("word " * words, 300.0, words, 0, 0, path=self.path)

    def wait(self, ready):
        end = time.monotonic() + _SECONDS
        while not ready():
            self.assertLess(time.monotonic(), end, "it took too long")
            pump(0.05)

    def test_the_fonts_are_the_right_weights(self):
        weights = [ImageFont.truetype(path, 12, index=index).getname()[1] for path, index in FONTS]
        self.assertEqual(weights, ["Regular", "Bold"])

    def test_opens_closes_and_shows_new_figures(self):
        shown = StatsWindow(lambda _what: None)
        shown.open()
        self.addCleanup(shown.window.close)
        self.assertTrue(shown.window.isVisible())
        size = shown.window.contentView().frame().size
        self.assertEqual((size.width, size.height), (WIDTH, HEIGHT))
        self.assertIn("No stats yet", shown.window.contentView().picture.accessibilityLabel())
        shown.window.close()
        self.assertFalse(shown.window.isVisible())
        day = {date.today().isoformat(): {"typed": 1234}}
        self.path.write_text(json.dumps({"days": day, "hours": [1234] + [0] * 23}))
        shown.open()
        self.assertTrue(shown.window.isVisible())
        view = shown.window.contentView()
        self.assertTrue(view.details.isHidden())
        left, top, right, bottom = WEEK_COLUMNS[-1]
        view.mouseMoved_(self.pointer_at((left + right) / 2, (top + bottom) / 2, shown.window))
        self.assertFalse(view.details.isHidden())
        self.assertLess(view.details.frame().origin.x, left)  # it is beside today's bar
        self.assertGreater(view.details.frame().origin.y, top - 60)
        view.mouseExited_(None)
        self.assertTrue(view.details.isHidden())
        self.assertIn("1,234 words", shown.window.contentView().picture.accessibilityLabel())

    def pointer_at(self, x, y, window, kind=NSEventTypeMouseMoved):
        make = NSEvent.mouseEventWithType_location_modifierFlags_timestamp_windowNumber_context_eventNumber_clickCount_pressure_
        return make(kind, (x, HEIGHT - y), 0, 0, window.windowNumber(), None, 0, 0, 0)

    def click(self, action, page, window):
        """As the window itself passes clicks on, to whatever is under them."""
        left, top, right, bottom = next(click.area for click in draw_page(page, FONTS, 1.0).clicks
                                        if click.action == action)
        window.sendEvent_(self.pointer_at((left + right) / 2, (top + bottom) / 2, window, NSEventTypeLeftMouseDown))

    def test_it_is_shrunk_for_a_small_screen(self):
        self.shrink(0.5)
        shown = StatsWindow(lambda _what: None)
        shown.open(Page.SETTINGS)
        self.addCleanup(shown.window.close)
        view = shown.window.contentView()
        self.assertEqual(tuple(view.frame().size), (WIDTH / 2, HEIGHT / 2))
        self.assertEqual(tuple(view.picture.frame().size), (WIDTH / 2, HEIGHT / 2))

    def test_the_room_on_a_small_screen(self):
        window, screen = stats_window._create(), Mock()
        for size, shrunk in (((4000, 3000), 1), ((WIDTH / 2, 3000), 0.5)):
            screen.visibleFrame.return_value = NSMakeRect(0, 0, *size)
            self.assertEqual(_REAL_SHRUNK(window, screen), shrunk)

    def test_a_setting_is_changed_with_two_clicks(self):
        shown = StatsWindow(lambda _what: None)
        shown.open()
        self.addCleanup(shown.window.close)
        picture = shown.window.contentView().picture
        self.click(("page", "settings"), Page.STATS, shown.window)
        self.wait(lambda: "Look for updates: On" in picture.accessibilityLabel())
        self.click(("set", "updates", "off"), Page.SETTINGS, shown.window)
        self.wait(lambda: "Look for updates: Off" in picture.accessibilityLabel())
        self.assertEqual(json.loads(self.settings.read_text()), {"updates": "off"})

    def test_a_typing_speed_is_typed(self):
        shown = StatsWindow(lambda _what: None)
        shown.open(Page.SETTINGS)
        self.addCleanup(shown.window.close)
        self.click(("ask", "typing"), Page.SETTINGS, shown.window)
        make = NSEvent.keyEventWithType_location_modifierFlags_timestamp_windowNumber_context_characters_charactersIgnoringModifiers_isARepeat_keyCode_
        for key in ("6", "9", "\x7f", "8", "\r"):
            shown.window.sendEvent_(make(NSEventTypeKeyDown, (0, 0), 0, 0, shown.window.windowNumber(), None, key, key,
                                         False, 0))
        picture = shown.window.contentView().picture
        self.wait(lambda: "My own typing speed: 68 wpm" in picture.accessibilityLabel())
        self.assertEqual(stats.load(self.path)["wpm"], 68)

    def test_a_phrase_appears_while_it_is_open(self):
        shown = StatsWindow(lambda _what: None)
        shown.open()
        self.addCleanup(shown.window.close)
        view, frame = shown.window.contentView(), shown.window.frame()
        picture = view.picture.image()
        self.record(1234)
        self.wait(lambda: "1,234 words" in view.picture.accessibilityLabel())
        self.assertIsNot(view.picture.image(), picture)
        self.assertEqual(shown.window.frame(), frame)
        self.assertTrue(view.details.isHidden())
        left, top, right, bottom = WEEK_COLUMNS[-1]
        view.mouseMoved_(self.pointer_at((left + right) / 2, (top + bottom) / 2, shown.window))
        tip = view._shown
        self.record(1000)  # while the pointer rests on today's bar
        self.wait(lambda: "2,234 words" in view.picture.accessibilityLabel())
        self.assertFalse(view.details.isHidden())
        self.assertNotEqual(view._shown.picture.tobytes(), tip.picture.tobytes())

    def test_the_words_go_up_while_somebody_talks(self):
        self.record(1000)
        shown = StatsWindow(lambda _what: None)
        shown.open()
        self.addCleanup(shown.window.close)
        picture = shown.window.contentView().picture
        LiveCount(self.live).update("phrase", "word " * 234, 60.0, 60.0)
        self.wait(lambda: "1,234 words" in picture.accessibilityLabel())

    def test_new_figures_that_cannot_be_shown_leave_the_last_ones(self):
        self.record(1234)
        shown = StatsWindow(lambda _what: None)
        shown.open()
        self.addCleanup(shown.window.close)
        with patch.object(stats_view, "to_nsimage", side_effect=OSError("private words")), \
                self.assertLogs(level="WARNING") as logs:
            self.record(1000)
            self.wait(lambda: logs.output)
        self.assertNotIn("private", logs.output[0])
        self.assertIn("1,234 words", shown.window.contentView().picture.accessibilityLabel())

    def test_closing_it_ends_the_watching(self):
        shown = StatsWindow(lambda _what: None)
        with patch.object(stats_watch, "saved_state", wraps=stats_watch.saved_state) as look:
            shown.open()
            self.wait(lambda: look.call_count > 2)
            shown.window.close()
            looks = look.call_count
            pump(1)
            self.assertEqual(look.call_count, looks)
        self.assertIsNone(shown.timer.timer)

    def test_details_that_cannot_be_drawn_are_only_logged(self):
        self.path.write_text(json.dumps({"days": {date.today().isoformat(): {"typed": 1}}, "hours": [1] + [0] * 23}))
        shown = StatsWindow(lambda _what: None)
        shown.open()
        self.addCleanup(shown.window.close)
        view = shown.window.contentView()
        with patch.object(stats_view, "to_nsimage", side_effect=OSError), self.assertLogs(level="ERROR"):
            view.show(view._tips[0])

    def test_a_failure_is_only_logged(self):
        with patch.object(stats_screen, "load", side_effect=OSError), self.assertLogs(level="ERROR"):
            StatsWindow(lambda _what: None).open()

    def test_a_damaged_file_still_opens_a_window(self):
        self.path.write_text("{")
        shown = StatsWindow(lambda _what: None)
        shown.open()
        self.addCleanup(shown.window.close)
        self.assertIn("damaged", shown.window.contentView().picture.accessibilityLabel())
