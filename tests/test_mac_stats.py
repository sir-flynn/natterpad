"""The stats window on a real Mac."""
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

if sys.platform != "darwin":
    raise unittest.SkipTest("Mac only")

from AppKit import NSEvent, NSEventTypeMouseMoved
from PIL import ImageFont

from natterpad import stats
from natterpad.desktop import stats_screen
from natterpad.desktop.stats_image import HEIGHT, WEEK_COLUMNS, WIDTH
from natterpad.macos import stats_view
from natterpad.macos.stats_window import FONTS, StatsWindow


class StatsWindowTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name, "stats.json")
        patcher = patch.object(stats_screen, "load", lambda: stats.load(self.path))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_fonts_are_the_right_weights(self):
        weights = [ImageFont.truetype(path, 12, index=index).getname()[1] for path, index in FONTS]
        self.assertEqual(weights, ["Regular", "Bold"])

    def test_opens_closes_and_shows_new_figures(self):
        shown = StatsWindow()
        shown.open()
        self.addCleanup(shown.window.close)
        self.assertTrue(shown.window.isVisible())
        size = shown.window.contentView().frame().size
        self.assertEqual((size.width, size.height), (WIDTH, HEIGHT))
        self.assertIn("No stats yet", shown.window.contentView().subviews()[0].accessibilityLabel())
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
        self.assertIn("1,234 words", shown.window.contentView().subviews()[0].accessibilityLabel())

    def pointer_at(self, x, y, window):
        make = NSEvent.mouseEventWithType_location_modifierFlags_timestamp_windowNumber_context_eventNumber_clickCount_pressure_
        return make(NSEventTypeMouseMoved, (x, HEIGHT - y), 0, 0, window.windowNumber(), None, 0, 0, 0)

    def test_details_that_cannot_be_drawn_are_only_logged(self):
        self.path.write_text(json.dumps({"days": {date.today().isoformat(): {"typed": 1}}, "hours": [1] + [0] * 23}))
        shown = StatsWindow()
        shown.open()
        self.addCleanup(shown.window.close)
        view = shown.window.contentView()
        with patch.object(stats_view, "to_nsimage", side_effect=OSError), self.assertLogs(level="ERROR"):
            view.show(view._tips[0])

    def test_a_failure_is_only_logged(self):
        with patch.object(stats_screen, "load", side_effect=OSError), self.assertLogs(level="ERROR"):
            StatsWindow().open()

    def test_a_damaged_file_still_opens_a_window(self):
        self.path.write_text("{")
        shown = StatsWindow()
        shown.open()
        self.addCleanup(shown.window.close)
        self.assertIn("damaged", shown.window.contentView().subviews()[0].accessibilityLabel())
