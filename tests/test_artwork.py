"""The colours can be read, and the icons tell the states apart."""
import re
import sys
import tempfile
import unittest
from itertools import combinations
from pathlib import Path

from natterpad import palette
from natterpad.desktop.look import Look

try:
    from PIL import Image, ImageChops
except ImportError:  # Linux has no icon of its own, so it does not install Pillow
    Image = None
else:
    from natterpad.desktop.icon import draw_app_icon, draw_icon
    sys.path.append(str(Path(__file__).parents[1] / "packaging"))
    from wizard_images import save_all

_WINDOW = Path(__file__).parents[1] / "natterpad" / "linux" / "popup_window.py"


def brightness(colour):
    parts = [int(colour[at:at + 2], 16) / 255 for at in (1, 3, 5)]
    red, green, blue = (part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4 for part in parts)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(first, second):
    dark, light = sorted(map(brightness, (first, second)))
    return (light + 0.05) / (dark + 0.05)


class PaletteTest(unittest.TestCase):
    def test_words_and_levels_stand_out(self):
        for text, behind in ((palette.THROAT, palette.POND), (palette.THROAT, palette.TOAD),
                             (palette.QUIET, palette.POND), (palette.POND, palette.STRIPE),
                             (palette.ALARM, palette.THROAT), (palette.CHARGING, palette.THROAT)):
            with self.subTest(text=text, behind=behind):
                self.assertGreaterEqual(contrast(text, behind), 4.5)

    def test_the_toad_shows_on_dark_and_light_taskbars(self):
        for skin in (palette.MOSS, palette.ASLEEP):
            for bar in ("#1b1b1d", "#f3f3f3"):
                with self.subTest(skin=skin, bar=bar):
                    self.assertGreaterEqual(contrast(skin, bar), 3)

    def test_the_linux_window_uses_the_same_colours(self):
        known = {value for name, value in vars(palette).items() if name.isupper()}
        used = set(re.findall(r"#[0-9a-f]{6}", _WINDOW.read_text(encoding="utf-8")))
        self.assertTrue(used)
        self.assertLessEqual(used, known)


@unittest.skipUnless(Image, "needs Pillow")
class IconTest(unittest.TestCase):
    def test_the_states_differ_without_colour(self):
        for size in (16, 24):
            pictures = {}
            for look in Look:
                icon = draw_icon(look).resize((size, size), Image.Resampling.LANCZOS)
                pictures[look] = Image.alpha_composite(Image.new("RGBA", icon.size, "#808080"), icon).convert("L")
            for first, second in combinations(Look, 2):
                with self.subTest(size=size, first=first, second=second):
                    changes = ImageChops.difference(pictures[first], pictures[second]).tobytes()
                    self.assertGreater(sum(change > 40 for change in changes), len(changes) / 10)

    def test_the_app_icon_comes_in_any_size(self):
        for size in (16, 32, 48, 256):
            icon = draw_app_icon(size, margin=0.1)
            self.assertEqual((icon.size, icon.getpixel((0, 0))[3]), ((size, size), 0))

    def test_the_installer_has_pictures_for_light_and_dark(self):
        with tempfile.TemporaryDirectory() as name:
            save_all(Path(name))
            sides = {theme: sorted(Path(name).glob(f"side-{theme}-*.png")) for theme in ("light", "dark")}
            self.assertEqual(len(list(Path(name).glob("corner-*.png"))), 5)
            self.assertEqual([len(paths) for paths in sides.values()], [5, 5])
            for paths in sides.values():
                for path in paths:
                    with Image.open(path) as picture:
                        self.assertAlmostEqual(picture.width / picture.height, 164 / 314, delta=0.005, msg=path.name)
            with Image.open(sides["light"][0]) as light, Image.open(sides["dark"][0]) as dark:
                self.assertGreater(brightness("#%02x%02x%02x" % light.getpixel((0, 0))), 0.5)
                self.assertLess(brightness("#%02x%02x%02x" % dark.getpixel((0, 0))), 0.1)


if __name__ == "__main__":
    unittest.main()
