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

from PIL import ImageFont

from natterpad import stats
from natterpad.desktop import stats_screen
from natterpad.desktop.stats_image import HEIGHT, WIDTH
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
        view.show(view._tips[0])
        self.assertFalse(view.details.isHidden())
        view.mouseExited_(None)
        self.assertTrue(view.details.isHidden())
        self.assertIn("1,234 words", shown.window.contentView().subviews()[0].accessibilityLabel())

    def test_a_failure_is_only_logged(self):
        with patch.object(stats_screen, "load", side_effect=OSError), self.assertLogs(level="ERROR"):
            StatsWindow().open()

    def test_a_damaged_file_still_opens_a_window(self):
        self.path.write_text("{")
        shown = StatsWindow()
        shown.open()
        self.addCleanup(shown.window.close)
        self.assertIn("damaged", shown.window.contentView().subviews()[0].accessibilityLabel())
