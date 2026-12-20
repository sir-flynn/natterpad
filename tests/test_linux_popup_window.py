"""The real pop-up window on a hidden screen. Needs Xvfb, and GTK for the system Python."""
import ctypes
import json
import os
import shutil
import subprocess
import sys
import time
import unittest
from pathlib import Path

_PYTHON = "/usr/bin/python3"
_WINDOW = Path(__file__).parents[1] / "natterpad/linux/popup_window.py"
_HEIGHT, _MARGIN = 600, 56  # of the screen, and what is left free below the pop-up
_MAP_STATE, _VIEWABLE = 23, 2
_WORDS = ("so here are some words that keep coming until they need several lines " * 3).split()

if sys.platform != "linux" or not shutil.which("Xvfb"):
    raise unittest.SkipTest("needs Linux and Xvfb")
if subprocess.run([_PYTHON, "-Ic", "import gi; gi.require_version('Gtk', '3.0')"],
                  stderr=subprocess.DEVNULL).returncode:
    raise unittest.SkipTest("needs GTK for the system Python")


def _lower_edge(place):
    return place and place[1] + place[3]


class Screen:
    """Finds the pop-up among the windows of an X display."""

    def __init__(self, display):
        self._x11 = ctypes.CDLL("libX11.so.6")
        self._x11.XOpenDisplay.restype = ctypes.c_void_p
        self._x11.XDefaultRootWindow.restype = ctypes.c_ulong
        self._display = ctypes.c_void_p(self._x11.XOpenDisplay(display.encode()))
        self._root = ctypes.c_ulong(self._x11.XDefaultRootWindow(self._display))

    def popup(self):
        """(x, y, width, height), or None if it is not showing."""
        root, parent, count = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_uint()
        windows = ctypes.POINTER(ctypes.c_ulong)()
        self._x11.XQueryTree(self._display, self._root, ctypes.byref(root), ctypes.byref(parent),
                             ctypes.byref(windows), ctypes.byref(count))
        for index in range(count.value):
            attributes = (ctypes.c_int * 64)()  # XWindowAttributes: first the place and size, and later map_state
            if self._x11.XGetWindowAttributes(self._display, ctypes.c_ulong(windows[index]), attributes) \
                    and attributes[2] > 300 and attributes[_MAP_STATE] == _VIEWABLE:
                return tuple(attributes[:4])
        return None

    def close(self):
        self._x11.XCloseDisplay(self._display)


class PopupWindowTest(unittest.TestCase):
    def setUp(self):
        answer, number = os.pipe()
        server = subprocess.Popen(["Xvfb", "-displayfd", str(number), "-screen", "0", f"1000x{_HEIGHT}x24"],
                                  pass_fds=[number], stderr=subprocess.DEVNULL)
        self.addCleanup(server.wait)
        self.addCleanup(server.terminate)
        os.close(number)
        with os.fdopen(answer) as file:
            display = f":{file.readline().strip()}"
        self.window = subprocess.Popen([_PYTHON, "-I", str(_WINDOW)], text=True, bufsize=1, stdin=subprocess.PIPE,
                                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                       env={"PATH": "/usr/bin:/bin", "DISPLAY": display, "GDK_BACKEND": "x11",
                                            "NO_AT_BRIDGE": "1"})
        self.addCleanup(self.window.communicate)  # which closes its input, so it ends
        self.assertEqual(self.window.stdout.readline(), "ready\n")
        self.screen = Screen(display)
        self.addCleanup(self.screen.close)

    def show(self, *phrases, hop=False):
        cards = [[[phrase, False, 1.0]] if phrase else [] for phrase in phrases]
        request = {"cards": cards, "listening": True, "seconds": 0, "hop": hop, "battery": [60, False]}
        self.window.stdin.write(json.dumps(request) + "\n")
        time.sleep(0.06)

    def wait_until_risen(self):
        deadline = time.monotonic() + 10
        while _lower_edge(place := self.screen.popup()) != _HEIGHT - _MARGIN:
            self.assertLess(time.monotonic(), deadline, f"it never got into place, and was at {place}")
            time.sleep(0.01)

    def test_it_grows_upwards_while_a_phrase_is_spoken(self):
        places = []
        self.show("")
        self.wait_until_risen()
        for count in range(len(_WORDS) + 1):
            self.show(" ".join(_WORDS[:count]))
            places.append(self.screen.popup())
        time.sleep(0.3)
        places = [place for place in (*places, self.screen.popup()) if place]
        self.assertEqual(len({(x, width) for x, _, width, _ in places}), 1)
        self.assertEqual(set(map(_lower_edge, places)), {_HEIGHT - _MARGIN}, f"its lower edge never moves: {places}")
        self.assertGreater(places[-1][3], places[1][3], "several lines need more room")
        self.assertLess(places[-1][3], 200)

    def test_it_rises_into_place_and_hears_the_voice(self):
        self.show("one")
        time.sleep(0.4)
        settled = self.screen.popup()
        self.window.stdin.write("{}\n")
        time.sleep(0.2)
        self.assertIsNone(self.screen.popup(), "it closes at once")
        view = json.dumps({"cards": [[["one", False, 1.0]]], "listening": True, "seconds": 0, "hop": False,
                           "battery": None})
        self.window.stdin.write(f'{view}\n{{"level": 5}}\n{{"level": 2}}\n')  # the level must not hide the words
        rising = []
        end = time.monotonic() + 0.6
        while time.monotonic() < end:
            if place := self.screen.popup():
                rising.append(place[1])
            time.sleep(0.005)
        rising = rising[rising.index(max(rising)):]  # it is where it was for a moment, while it can't be seen yet
        self.assertGreater(rising[0], settled[1] + 5)
        self.assertEqual(rising, sorted(rising, reverse=True))
        self.assertEqual(self.screen.popup()[:2], settled[:2])
        self.assertIsNone(self.window.poll())

    def test_it_hops_and_lands(self):
        self.show("one")
        time.sleep(0.4)
        settled = self.screen.popup()
        self.show("one", hop=True)
        tops = []
        end = time.monotonic() + 1.4
        while time.monotonic() < end:
            tops.append(self.screen.popup()[1])
            time.sleep(0.01)
        self.assertLess(min(tops), settled[1] - 10)
        self.assertLessEqual(max(tops), settled[1], "it never sinks below its place")
        self.assertEqual(self.screen.popup(), settled)
        self.show("one", hop=True)
        time.sleep(0.1)
        self.show("one")
        self.assertEqual(self.screen.popup(), settled, "the next phrase is where it always is")

    def test_it_shrinks_again(self):
        self.show("one")
        time.sleep(0.3)
        alone = self.screen.popup()
        self.show("one", "two", " ".join(_WORDS))
        time.sleep(0.3)
        self.assertGreater(self.screen.popup()[3], 2 * alone[3])
        self.show("one")
        time.sleep(0.3)
        self.assertEqual(self.screen.popup(), alone)


if __name__ == "__main__":
    unittest.main()
