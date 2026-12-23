"""The real stats window on a hidden screen, with made-up figures."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from PIL import ImageColor, ImageGrab

from natterpad import stats, suggestions
from natterpad.desktop.clicks import HEIGHT, WIDTH, Page
from natterpad.desktop.stats_image import WEEK_COLUMNS
from natterpad.desktop.pages import draw_page
from natterpad.linux.stats_picture import find_fonts
from natterpad.live_count import LiveCount
from natterpad.palette import LEAF, STRIPE, THROAT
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

    def open(self, draw, page="stats"):
        """The place and size of the window."""
        environment = {"PATH": "/usr/bin:/bin", "HOME": str(self.home), "XDG_STATE_HOME": str(self.home),
                       "XDG_CONFIG_HOME": str(self.home),
                       "XDG_RUNTIME_DIR": str(self.home), "DISPLAY": self.screen.name, "GDK_BACKEND": "x11",
                       "GSK_RENDERER": "cairo", "GTK_A11Y": "none", "GSETTINGS_BACKEND": "memory",
                       "DBUS_SESSION_BUS_ADDRESS": f"unix:path={self.home}/none"}  # never the user's own
        self.window = subprocess.Popen([SYSTEM_PYTHON, "-I", str(_ROOT / "natterpad/linux/stats_window.py"),
                                        "natterpad.test.stats", page, *draw], cwd=_ROOT, env=environment, text=True,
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
        self.assertLess(self.drawn(STRIPE), 6000)
        self.record(1234)
        self.wait(lambda: self.drawn(STRIPE) > 8000)
        time.sleep(1)
        self.assertEqual(self.drawings(), 2)
        self.assertEqual(self.screen.window(), place)

    def test_the_words_go_up_while_somebody_talks(self):
        stats.reset(self.path)
        self.open(_COUNTED)
        LiveCount(self.path.with_name("talking.json")).update("phrase", "word " * 1234, 300.0, 300.0)
        self.wait(lambda: self.drawn(STRIPE) > 8000)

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

    def click(self, place, x, y):
        """In points of the page."""
        self.screen.point(place[0] + (place[2] - WIDTH) / 2 + x, place[1] + (place[3] - HEIGHT) / 2 + y)
        time.sleep(0.3)
        self.screen.click()

    def middle_of(self, action, page):
        """Where the middle of what does this is, which must not need the user's own files."""
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.home)}):
            clicks = draw_page(page, find_fonts(), 1.0).clicks
        left, top, right, bottom = next(click.area for click in clicks if click.action == action)
        return (left + right) / 2, (top + bottom) / 2

    def test_a_setting_is_changed_with_two_clicks(self):
        place = self.open(_COUNTED)
        self.click(place, *self.middle_of(("page", "settings"), Page.STATS))
        self.wait(lambda: self.drawn(LEAF) < 3000)
        self.click(place, *self.middle_of(("set", "dial", "letter"), Page.SETTINGS))
        saved = self.home / "natterpad/settings.json"
        self.wait(saved.exists)
        self.assertEqual(json.loads(saved.read_text()), {"dial": "letter"})
        self.assertEqual(self.screen.window(), place)

    def test_a_page_is_drawn_once_after_a_click_on_its_tab(self):
        place = self.open(_COUNTED)
        for number, (page, other) in enumerate(((Page.STATS, Page.SETTINGS), (Page.SETTINGS, Page.STATS)), 2):
            self.click(place, *self.middle_of(("page", other), page))
            self.wait(lambda: self.drawings() == number)
            time.sleep(2.5)
            self.assertEqual(self.drawings(), number, "nothing has changed since")
        self.record(5000)
        self.wait(lambda: self.drawings() == 4)

    def test_a_suggested_name_is_only_used_after_a_click(self):
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.home)}):
            for name, heard in (("scOS", "es cos"), ("git push", "git pull")):
                suggestions.suggest(name, heard)
            asked = suggestions.waiting()[0].id
        place = self.open(_COUNTED, "names")
        for keys in ("Return", "space", "Tab", "Return", "space", "y"):
            self.screen.press(keys)
        time.sleep(1)
        saved = self.home / "natterpad/names.txt"
        self.assertFalse(saved.exists(), "no key says yes")
        self.click(place, *self.middle_of(("suggestion", asked, "yes"), Page.NAMES))
        for _ in range(3):
            self.screen.click()
        self.wait(saved.exists)
        self.wait(lambda: self.drawings() >= 2)
        self.screen.click()
        time.sleep(2)
        self.assertIn("scOS = es cos", saved.read_text())
        self.assertNotIn("git", saved.read_text(), "the next question needs an answer of its own")
        self.assertEqual(self.screen.window(), place)

    def test_quick_clicks_are_all_saved(self):
        place = self.open(_COUNTED, "settings")
        wanted = {"dial": "letter", "stats": "off", "updates": "off", "email": "off"}
        places = [self.middle_of(("set", *change), Page.SETTINGS) for change in wanted.items()]
        for x, y in places:
            self.screen.point(place[0] + (place[2] - WIDTH) / 2 + x, place[1] + (place[3] - HEIGHT) / 2 + y)
            time.sleep(0.05)
            self.screen.click()
        saved = self.home / "natterpad/settings.json"
        self.wait(lambda: saved.exists() and json.loads(saved.read_text()) == wanted)

    def test_quick_clicks_on_the_typing_speed_all_count(self):
        place = self.open(_DRAW, "settings")
        before = json.loads(self.path.read_text())["wpm"]
        x, y = self.middle_of(("typing", "up"), Page.SETTINGS)
        self.screen.point(place[0] + (place[2] - WIDTH) / 2 + x, place[1] + (place[3] - HEIGHT) / 2 + y)
        time.sleep(0.05)
        for _ in range(3):
            self.screen.click()
        self.wait(lambda: json.loads(self.path.read_text())["wpm"] == before + 15)

    def test_a_typing_speed_is_typed(self):
        place = self.open(_COUNTED, "settings")
        x, y = self.middle_of(("ask", "typing"), Page.SETTINGS)

        def speed():
            return json.loads(self.path.read_text())["wpm"]
        self.click(place, x, y)
        time.sleep(0.3)
        self.screen.press("9", "9", "Escape")
        self.click(place, x, y)
        time.sleep(0.3)
        self.screen.press("6", "8", "Return")
        self.wait(lambda: speed() == 68)
        self.wait(lambda: self.drawings() == 2)
        self.assertEqual(self.screen.window(), place, "Escape closed only the field")
        self.click(place, x, y)
        time.sleep(0.3)
        self.screen.press("7", "2")
        self.click(place, *self.middle_of(("set", "dial", "letter"), Page.SETTINGS))
        self.wait(lambda: speed() == 72)
        self.wait((self.home / "natterpad/settings.json").exists)

    def test_a_page_asked_for_during_a_drawing_is_the_one_that_stays(self):
        place = self.open(("/bin/sh", "-c", 'sleep 0.5; exec "$@"', "sh", *_DRAW))
        self.record(5000)
        time.sleep(0.4)  # the drawing of the stats has begun
        self.click(place, *self.middle_of(("page", "settings"), Page.STATS))
        self.wait(lambda: self.drawn(LEAF) < 3000)
        self.record(100)
        time.sleep(2)
        self.assertLess(self.drawn(LEAF), 3000)

    def test_an_unknown_page_shows_the_stats(self):
        self.open(_DRAW, "nonsense")
        self.wait(lambda: self.drawn(STRIPE) > 5000)

    def test_the_program_ends_when_the_window_closes(self):
        self.open(_DRAW)
        self.screen.close_window()
        self.window.wait(_SECONDS)


if __name__ == "__main__":
    unittest.main()
