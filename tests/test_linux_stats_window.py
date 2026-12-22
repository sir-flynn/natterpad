"""The real stats window on a hidden screen, with made-up figures."""
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

from natterpad.desktop.stats_image import HEIGHT, WIDTH
from tests.hidden_screen import SYSTEM_PYTHON, Screen, skip_without

_ROOT = Path(__file__).parents[1]
_DRAW = (sys.executable, "-m", "natterpad.linux.stats_picture")
_FAIL = (sys.executable, "-c", "import sys; sys.exit('private words')")

skip_without("4.0")


class StatsWindowTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = folder.name
        stats = Path(self.home, "natterpad/stats.json")
        stats.parent.mkdir()
        stats.write_text(json.dumps({"days": {date.today().isoformat(): {"typed": 1234}},
                                     "hours": [0] * 9 + [1234] + [0] * 14}))
        self.screen = Screen(self, 1280, 900)

    def open(self, draw):
        """The size of the window, and what it writes to the log."""
        environment = {"PATH": "/usr/bin:/bin", "HOME": self.home, "XDG_STATE_HOME": self.home,
                       "XDG_RUNTIME_DIR": self.home, "DISPLAY": self.screen.name, "GDK_BACKEND": "x11",
                       "GSK_RENDERER": "cairo", "GTK_A11Y": "none", "GSETTINGS_BACKEND": "memory",
                       "DBUS_SESSION_BUS_ADDRESS": f"unix:path={self.home}/none"}  # never the user's own
        window = subprocess.Popen([SYSTEM_PYTHON, "-I", str(_ROOT / "natterpad/linux/stats_window.py"),
                                   "natterpad.test.stats", *draw], cwd=_ROOT, env=environment, text=True,
                                  stderr=subprocess.PIPE)
        try:
            place = self.screen.wait_for_window()
        finally:
            window.terminate()
            log = window.communicate()[1]
        self.assertIsNotNone(place, log)
        return place[2:], log

    def test_it_shows_the_stats(self):
        (width, height), log = self.open(_DRAW)
        self.assertNotIn("could not be drawn", log)
        self.assertGreaterEqual(width, WIDTH)
        self.assertGreaterEqual(height, HEIGHT)

    def test_a_failure_is_shown_and_logged_without_its_words(self):
        (_, height), log = self.open(_FAIL)
        self.assertLess(height, HEIGHT, "only a line of text")
        self.assertIn("the stats could not be drawn: CalledProcessError", log)
        self.assertNotIn("private", log)


if __name__ == "__main__":
    unittest.main()
