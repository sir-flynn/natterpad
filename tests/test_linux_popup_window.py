"""The real pop-up window on a hidden screen."""
import json
import subprocess
import sys
import time
import unittest
from pathlib import Path

from PIL import ImageColor, ImageGrab

from natterpad.battery import Battery
from natterpad.palette import CHARGING
from tests.hidden_screen import SYSTEM_PYTHON, Screen, skip_without

if sys.platform == "linux":
    from natterpad.linux.popup import battery_picture

_WINDOW = Path(__file__).parents[1] / "natterpad/linux/popup_window.py"
_HEIGHT, _MARGIN = 600, 56  # of the screen, and what is left free below the pop-up
_WORDS = ("so here are some words that keep coming until they need several lines " * 3).split()

skip_without("3.0")


def _lower_edge(place):
    return place and place[1] + place[3]


class PopupWindowTest(unittest.TestCase):
    def setUp(self):
        self.screen = Screen(self, 1000, _HEIGHT)
        self.window = subprocess.Popen([SYSTEM_PYTHON, "-I", str(_WINDOW)], text=True, bufsize=1,
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                       env={"PATH": "/usr/bin:/bin", "DISPLAY": self.screen.name, "GDK_BACKEND": "x11",
                                            "NO_AT_BRIDGE": "1"})
        self.addCleanup(self.window.communicate)  # which closes its input, so it ends
        self.assertEqual(self.window.stdout.readline(), "ready\n")

    battery = None

    def show(self, *phrases, hop=False):
        cards = [[[phrase, False, 1.0]] if phrase else [] for phrase in phrases]
        request = {"cards": cards, "listening": True, "seconds": 0, "hop": hop, "battery": self.battery}
        self.window.stdin.write(json.dumps(request) + "\n")
        time.sleep(0.06)

    def wait_until_risen(self):
        deadline = time.monotonic() + 10
        while _lower_edge(place := self.screen.window()) != _HEIGHT - _MARGIN:
            self.assertLess(time.monotonic(), deadline, f"it never got into place, and was at {place}")
            time.sleep(0.01)

    def test_it_grows_upwards_while_a_phrase_is_spoken(self):
        places = []
        self.show("")
        self.wait_until_risen()
        for count in range(len(_WORDS) + 1):
            self.show(" ".join(_WORDS[:count]))
            places.append(self.screen.window())
        time.sleep(0.3)
        places = [place for place in (*places, self.screen.window()) if place]
        self.assertEqual(len({(x, width) for x, _, width, _ in places}), 1)
        self.assertEqual(set(map(_lower_edge, places)), {_HEIGHT - _MARGIN}, f"its lower edge never moves: {places}")
        self.assertGreater(places[-1][3], places[1][3], "several lines need more room")
        self.assertLess(places[-1][3], 200)

    def test_the_battery_and_its_time_fit_beside_one_line(self):
        self.show("one")
        self.wait_until_risen()
        before = self.screen.window()
        self.battery = [battery_picture(Battery(60, True)), "1h 20m"]
        self.show("one")
        deadline = time.monotonic() + 10
        while ImageColor.getrgb(CHARGING) not in self.colours():
            self.assertLess(time.monotonic(), deadline, "the battery never appeared")
            time.sleep(0.05)
        self.assertEqual(self.screen.window(), before)

    def colours(self):
        shown = ImageGrab.grab(xdisplay=self.screen.name)
        return {colour for _, colour in shown.getcolors(shown.width * shown.height)}

    def test_it_rises_into_place_and_hears_the_voice(self):
        self.show("one")
        time.sleep(0.4)
        settled = self.screen.window()
        self.window.stdin.write("{}\n")
        time.sleep(0.2)
        self.assertIsNone(self.screen.window(), "it closes at once")
        view = json.dumps({"cards": [[["one", False, 1.0]]], "listening": True, "seconds": 0, "hop": False,
                           "battery": None})
        self.window.stdin.write(f'{view}\n{{"level": 5}}\n{{"level": 2}}\n')  # the level must not hide the words
        rising = []
        end = time.monotonic() + 0.6
        while time.monotonic() < end:
            if place := self.screen.window():
                rising.append(place[1])
            time.sleep(0.005)
        rising = rising[rising.index(max(rising)):]  # it is where it was for a moment, while it can't be seen yet
        self.assertGreater(rising[0], settled[1] + 5)
        self.assertEqual(rising, sorted(rising, reverse=True))
        self.assertEqual(self.screen.window()[:2], settled[:2])
        self.assertIsNone(self.window.poll())

    def test_it_hops_and_lands(self):
        self.show("one")
        time.sleep(0.4)
        settled = self.screen.window()
        self.show("one", hop=True)
        tops = []
        end = time.monotonic() + 1.4
        while time.monotonic() < end:
            tops.append(self.screen.window()[1])
            time.sleep(0.01)
        self.assertLess(min(tops), settled[1] - 10)
        self.assertLessEqual(max(tops), settled[1], "it never sinks below its place")
        self.assertEqual(self.screen.window(), settled)
        self.show("one", hop=True)
        time.sleep(0.1)
        self.show("one")
        self.assertEqual(self.screen.window(), settled, "the next phrase is where it always is")

    def test_it_shrinks_again(self):
        self.show("one")
        time.sleep(0.3)
        alone = self.screen.window()
        self.show("one", "two", " ".join(_WORDS))
        time.sleep(0.3)
        self.assertGreater(self.screen.window()[3], 2 * alone[3])
        self.show("one")
        time.sleep(0.3)
        self.assertEqual(self.screen.window(), alone)


if __name__ == "__main__":
    unittest.main()
