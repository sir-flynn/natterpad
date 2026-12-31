"""What draws the stats for the window on Linux."""
import base64
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

if sys.platform != "linux":
    raise unittest.SkipTest("Linux only")

from PIL import Image, ImageFont

from natterpad.desktop.clicks import HEIGHT, WIDTH
from natterpad.linux import stats_picture

_ROOT = Path(__file__).parents[1]


class StatsPictureTest(unittest.TestCase):
    def draw(self, *room, days, asked=("stats",)):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "natterpad/stats.json")
            path.parent.mkdir()
            path.write_text(json.dumps({"days": days, "hours": [0] * 9 + [1234] + [0] * 14}))
            result = subprocess.run([sys.executable, "-m", "natterpad.linux.stats_picture", *map(str, room),
                                     *asked], cwd=_ROOT,
                                    env={**os.environ, "XDG_STATE_HOME": folder, "XDG_CONFIG_HOME": folder},
                                    capture_output=True, check=True)
        self.screen = json.loads(result.stdout)
        return self.screen["size"], self.screen["text"], self.size(self.screen["picture"])

    def size(self, picture):
        return Image.open(io.BytesIO(base64.b64decode(picture))).size

    def setUp(self):
        try:
            ImageFont.truetype(*stats_picture.find_fonts().regular[:1])
        except OSError:
            self.skipTest("there is no font")

    def test_sharp_on_a_scaled_screen(self):
        size, text, pixels = self.draw(1.5, 1920, 1080, days={date.today().isoformat(): {"typed": 1234}})
        self.assertEqual((size, pixels), ([WIDTH, HEIGHT], (WIDTH * 3 // 2, HEIGHT * 3 // 2)))
        self.assertIn("1,234 words", text)
        self.assertGreater(len(self.screen["tips"]), 24, "one for each hour, and more")
        for (left, top, right, bottom), corner, picture in self.screen["tips"]:
            self.assertTrue(0 <= left < right <= pixels[0] and 0 <= top < bottom <= pixels[1])
            for start, length, whole in zip(corner, self.size(picture), pixels):
                self.assertTrue(0 <= start and start + length <= whole, "it is inside the picture")

    def test_shrunk_for_a_small_screen(self):
        size, text, pixels = self.draw(2, 470, 1080, days={})
        self.assertEqual((size, pixels), ([WIDTH // 2, HEIGHT // 2], (WIDTH, HEIGHT)))
        self.assertIn("No stats yet", text)
        self.assertEqual(self.screen["tips"], [])

    def test_a_click_is_done_before_the_page_is_drawn(self):
        self.draw(1, 1920, 1080, days={}, asked=("settings", '["set", "dial", "letter"]', '["set", "stats", "off"]'))
        self.assertIn("Dial moves by: Letter", self.screen["text"])
        self.assertIn("Count my words: Off", self.screen["text"], "each of them")
        self.assertIn(["set", "dial", "word"], [action for _, action in self.screen["clicks"]])
        self.assertTrue(self.screen["state"][1], "the settings file is watched")

    def test_a_click_that_fails_still_shows_the_page(self):
        self.draw(1, 1920, 1080, days={}, asked=("settings", '["set", "dial", "sideways"]'))
        self.assertIn("Dial moves by: Word", self.screen["text"])

    def test_my_styles_opens_a_file_with_examples(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": folder}), \
                mock.patch.object(stats_picture, "open_file") as open_file:
            stats_picture._open("styles")
            path = Path(folder, "natterpad/styles.txt")
            open_file.assert_called_once_with(str(path), "")
            self.assertIn("# WhatsApp, Mum = no full stop, end with xx\n", path.read_text())

    def test_the_usual_fonts_without_fontconfig(self):
        for problem in (OSError, subprocess.CalledProcessError(1, "fc-match")):
            with mock.patch.object(stats_picture.subprocess, "run", side_effect=problem):
                self.assertEqual(stats_picture.find_fonts().regular[0], "DejaVuSans.ttf")


if __name__ == "__main__":
    unittest.main()
