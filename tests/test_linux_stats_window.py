"""The real stats window on a hidden screen, with made-up figures."""
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from PIL import ImageColor, ImageGrab

from natterpad import stats
from natterpad.desktop.stats_image import HEIGHT, WEEK_COLUMNS, WIDTH
from natterpad.palette import STRIPE, THROAT
from tests.hidden_screen import SYSTEM_PYTHON, Screen, skip_without

_ROOT = Path(__file__).parents[1]
_DRAW = (sys.executable, "-m", "natterpad.linux.stats_picture")
_FAIL = (sys.executable, "-c", "import sys; sys.exit('private words')")
# Draws the stats, and notes each time in a file. Fails while there is a file named "broken".
_COUNTED = ("/bin/sh", "-c", 'echo >> "$HOME/drawings"; [ ! -e "$HOME/broken" ] && exec "$@"', "sh", *_DRAW)
_SECONDS = 20

skip_without("4.0")


class StatsWindowTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.path = self.home / "natterpad/stats.json"
        self.record(1234)
        self.screen = Screen(self, 1280, 900)

    def record(self, words):
        stats.record_phrase("word " * words, 300.0, words, 0, 0, path=self.path)

    def open(self, draw):
        """The place and size of the window."""
        environment = {"PATH": "/usr/bin:/bin", "HOME": str(self.home), "XDG_STATE_HOME": str(self.home),
                       "XDG_RUNTIME_DIR": str(self.home), "DISPLAY": self.screen.name, "GDK_BACKEND": "x11",
                       "GSK_RENDERER": "cairo", "GTK_A11Y": "none", "GSETTINGS_BACKEND": "memory",
                       "DBUS_SESSION_BUS_ADDRESS": f"unix:path={self.home}/none"}  # never the user's own
        self.window = subprocess.Popen([SYSTEM_PYTHON, "-I", str(_ROOT / "natterpad/linux/stats_window.py"),
                                        "natterpad.test.stats", *draw], cwd=_ROOT, env=environment, text=True,
                                       stderr=subprocess.PIPE)
        self.addCleanup(self.close)
        place = self.screen.wait_for_window()
        self.assertIsNotNone(place, "no window")
        return place

    def close(self):
        """What it wrote to the log."""
        if self.window.stderr.closed:
            return ""
        self.window.terminate()
        return self.window.communicate()[1]

    def picture(self):
        return ImageGrab.grab(xdisplay=self.screen.name).convert("RGB")

    def wait(self, ready):
        end = time.monotonic() + _SECONDS
        while not ready():
            self.assertLess(time.monotonic(), end, "it took too long")
            time.sleep(0.05)

    def drawn(self, colour):
        """How much of a colour is on the screen."""
        picture = self.picture()
        counts = {found: count for count, found in picture.getcolors(picture.width * picture.height)}
        return counts.get(ImageColor.getrgb(colour), 0)

    def drawings(self):
        return len((self.home / "drawings").read_text().splitlines())

    def test_it_shows_the_stats(self):
        width, height = self.open(_DRAW)[2:]
        self.assertNotIn("could not be drawn", self.close())
        self.assertGreaterEqual(width, WIDTH)
        self.assertGreaterEqual(height, HEIGHT)

    def test_a_failure_is_shown_and_logged_without_its_words(self):
        height = self.open(_FAIL)[3]
        self.assertLess(height, HEIGHT, "only a line of text")
        log = self.close()
        self.assertIn("the stats could not be drawn: CalledProcessError", log)
        self.assertNotIn("private", log)

    def test_a_phrase_appears_while_it_is_open(self):
        stats.reset(self.path)
        place = self.open(_COUNTED)
        time.sleep(1)
        self.assertEqual(self.drawings(), 1, "nothing has changed yet")
        self.assertLess(self.drawn(STRIPE), 1500)
        self.record(1234)
        self.wait(lambda: self.drawn(STRIPE) > 5000)
        time.sleep(1)
        self.assertEqual(self.drawings(), 2)
        self.assertEqual(self.screen.window(), place)

    def test_a_failed_update_keeps_the_picture(self):
        self.open(_COUNTED)
        self.wait(lambda: self.drawn(STRIPE) > 5000)
        before = self.picture()
        time.sleep(0.5)
        self.assertEqual(self.drawings(), 1, "nothing has changed yet")
        (self.home / "broken").touch()
        self.record(5000)
        self.wait(lambda: self.drawings() == 2)
        time.sleep(0.5)
        self.assertEqual(self.picture().tobytes(), before.tobytes())
        (self.home / "broken").unlink()
        self.record(5000)
        self.wait(lambda: self.picture().tobytes() != before.tobytes())
        self.assertIn("the stats could not be drawn: CalledProcessError", self.close())

    def test_the_details_under_a_resting_pointer_are_renewed(self):
        x, y, width, height = self.open(_COUNTED)
        self.wait(lambda: self.drawn(STRIPE) > 5000)
        left, top, right, bottom = WEEK_COLUMNS[-1]
        x += (width - WIDTH) / 2  # the edges are equally wide, and the title bar is less high than half a column
        y += (height - HEIGHT) / 2
        middle = y + (top + bottom) / 2
        details = (round(x + left - 200), round(middle - 20), round(x + left - 20), round(middle + 20))  # inside them
        plain = self.picture().crop(details)
        self.screen.point(x + (left + right) / 2, middle)
        self.wait(lambda: self.picture().crop(details).tobytes() != plain.tobytes())
        before = self.picture().crop(details)
        self.record(5000)
        self.wait(lambda: self.picture().crop(details).tobytes() != before.tobytes())
        colours = {colour: count for count, colour in self.picture().crop(details).getcolors(10_000)}
        self.assertEqual(max(colours, key=colours.get), ImageColor.getrgb(THROAT), "they are still there")

    def test_the_program_ends_when_the_window_closes(self):
        self.open(_DRAW)
        self.screen.close_window()
        self.window.wait(_SECONDS)


if __name__ == "__main__":
    unittest.main()
