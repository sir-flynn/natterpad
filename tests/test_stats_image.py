"""The picture in the stats window."""
import unittest
from datetime import date

try:
    from PIL import ImageColor, ImageFont
except ImportError:
    raise unittest.SkipTest("Pillow is only installed where the stats have a window") from None

from unittest.mock import patch

from natterpad import stats
from natterpad.desktop import canvas, stats_screen
from natterpad.desktop.stats_image import HEIGHT, WIDTH, draw_stats
from natterpad.desktop.stats_tips import draw_tips, find_tip
from natterpad.palette import LEAF, POND, REED, STRIPE

_TODAY = date(2026, 12, 19)
_DAY = {"typed": 100, "spoken": 110, "phrases": 5, "characters": 500, "seconds": 50, "longest": 30}


class StatsImageTest(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(canvas.Canvas, "_font", lambda _self, size, _bold: ImageFont.load_default(size))
        patcher.start()
        self.addCleanup(patcher.stop)

    def draw(self, days, hours, scale=1.0):
        image = draw_stats({"days": days, "hours": hours, "wpm": 40}, _TODAY, None, scale)
        self.assertEqual(image.size, (round(WIDTH * scale), round(HEIGHT * scale)))
        return {colour: count for count, colour in image.getcolors(image.width * image.height)}

    def test_todays_words_and_the_busiest_hour_are_yellow(self):
        yellow, green = ImageColor.getrgb(STRIPE), ImageColor.getrgb(LEAF)
        today = self.draw({"2026-12-19": _DAY}, [100] + [0] * 23)
        yesterday = self.draw({"2026-12-18": _DAY}, [100] + [0] * 23)
        self.assertGreater(today[yellow], yesterday[yellow])
        self.assertGreater(yesterday[green], today[green])

    def test_every_amount_can_be_drawn(self):
        huge = {name: 10 ** 9 for name in (*stats.COUNTS, stats.LONGEST)}
        for scale in (0.6, 1.25, 2):
            for day, hours in (({}, [0] * 24), (_DAY, [1] * 24), (huge, [10 ** 9] * 24)):
                with self.subTest(scale=scale, typed=day.get("typed")):
                    self.assertGreater(self.draw({"2026-12-19": day}, hours, scale)[ImageColor.getrgb(POND)], 1000)

    def test_impossible_figures_count_as_damaged(self):
        for number in (float("inf"), 10 ** 400):
            data = {"days": {"2026-12-19": {**_DAY, "characters": number}}, "hours": [0] * 24, "wpm": 40}
            with self.subTest(number=str(number)[:4]), patch.object(stats_screen, "load", lambda data=data: data):
                self.assertIn("damaged", stats_screen.draw_saved(None, 1.0).text)

    def test_every_bar_has_details_inside_the_window(self):
        for scale in (0.6, 1, 2):
            tips = draw_tips({"days": {"2026-12-19": _DAY}, "hours": [1] * 24, "wpm": 40}, _TODAY, None, scale)
            self.assertEqual(len(tips), 2 + 7 + 24)
            for tip in tips:
                left, top, right, bottom = tip.area
                self.assertIs(find_tip(tips, (left + right) / 2, (top + bottom) / 2), tip)
                x, y = tip.corner
                self.assertGreaterEqual(min(x, y), 0)
                self.assertLessEqual(x + tip.picture.width, WIDTH * scale)
                self.assertLessEqual(y + tip.picture.height, HEIGHT * scale)
                self.assertTrue(x >= right or x + tip.picture.width <= left or y >= bottom)  # doesn't cover its bar
        self.assertIsNone(find_tip(tips, 1, 1))

    def test_no_stats_yet(self):
        self.assertNotIn(ImageColor.getrgb(REED), self.draw({}, [0] * 24))  # no panels
