"""The real tray icon on a bus of its own, with a pretend top bar.

Needs dbus-daemon, and D-Bus for the system Python.
"""
import json
import select
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

_PYTHON = "/usr/bin/python3"
_BAR = Path(__file__).with_name("fake_bar.py")
_ICON = Path(__file__).parents[1] / "natterpad/linux/tray_icon.py"
_MENU = [["Ready", None, True], ["Keypad battery: None", None, False], ["", None, True], ["Stats_1", "stats", True]]
_PICTURE = [[1, "/wAA/w=="]]  # one blue pixel

if sys.platform != "linux" or not shutil.which("dbus-daemon"):
    raise unittest.SkipTest("needs Linux and dbus-daemon")
if subprocess.run([_PYTHON, "-Ic", "from gi.repository import Gio"], stderr=subprocess.DEVNULL).returncode:
    raise unittest.SkipTest("needs D-Bus for the system Python")


class TrayIconTest(unittest.TestCase):
    def setUp(self):
        daemon = subprocess.Popen(["dbus-daemon", "--session", "--nofork", "--print-address"], text=True,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.addCleanup(daemon.communicate)
        self.addCleanup(daemon.terminate)
        self.environment = {"PATH": "/usr/bin:/bin", "DBUS_SESSION_BUS_ADDRESS": daemon.stdout.readline().strip()}
        self.icon = self.start(_ICON)
        self.assertEqual(self.icon.stdout.readline(), b"ready\n")
        self.bar = self.start(_BAR)
        self.hear("ready")

    def start(self, script):
        """Unbuffered, so that select sees every line that is still to be read."""
        process = subprocess.Popen([_PYTHON, "-I", str(script)], bufsize=0, stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=self.environment)
        self.addCleanup(process.communicate)  # which closes its input, so it ends
        return process

    def show(self, status="Ready", pictures=_PICTURE, menu=_MENU):
        self.send(self.icon, {"status": status, "pictures": pictures, "menu": menu})

    def tell(self, *command):
        self.send(self.bar, command)

    def send(self, process, message):
        process.stdin.write(json.dumps(message).encode() + b"\n")

    def next_line(self, process):
        self.assertTrue(select.select([process.stdout], [], [], 5)[0], "nothing came")
        return json.loads(process.stdout.readline())

    def hear(self, kind):
        """The next news of this kind."""
        while kind not in (news := self.next_line(self.bar)):
            pass
        return news[kind]

    def test_a_bar_shows_it(self):
        self.show()
        self.tell("start")
        self.assertTrue(self.hear("registered"))
        self.tell("look")
        shown = self.hear("shown")
        self.assertEqual(shown["IconPixmap"], [[1, 1, "ff0000ff"]], "alpha, red, green, blue")
        self.assertEqual(shown["ToolTip"], ["", [], "Natterpad", "Ready"])
        self.assertEqual((shown["Id"], shown["Status"], shown["ItemIsMenu"]), ("natterpad", "Active", True))
        self.tell("layout")
        self.assertEqual(self.hear("rows"), [
            [1, {"label": "Ready", "enabled": False, "visible": True}],
            [2, {"label": "Keypad battery: None", "enabled": False, "visible": False}],
            [3, {"type": "separator"}],
            [4, {"label": "Stats__1", "enabled": True, "visible": True}]])
        self.tell("properties", 4, 99)
        self.assertEqual([number for number, _ in self.hear("properties")], [4])
        self.tell("wrong")
        self.assertEqual(self.hear("refused"), "org.freedesktop.DBus.Error.InvalidArgs")

    def test_it_follows_changes(self):
        self.tell("start")
        self.show()
        self.hear("registered")
        self.show("Listening", [[1, "/wAAAA=="]], [["Listening", None, True], *_MENU[1:]])
        signals = {}
        while len(signals) < 3:
            news = self.next_line(self.bar)
            signals[news["signal"]] = news["arguments"]
        changed = [[1, {"label": "Listening", "enabled": False, "visible": True}]]
        self.assertEqual(signals, {"ItemsPropertiesUpdated": [changed, []], "NewIcon": [], "NewToolTip": []})
        self.tell("look")
        self.assertEqual(self.hear("shown")["IconPixmap"], [[1, 1, "ff000000"]])

    def test_it_comes_back_when_the_bar_restarts(self):
        self.show()
        for _ in range(2):
            self.tell("start")
            self.assertTrue(self.hear("registered"))
            self.tell("stop")
            self.hear("stopped")

    def test_only_a_click_on_an_item_is_a_choice(self):
        self.show()
        self.tell("start")
        self.hear("registered")
        self.tell("look")
        for number, kind in ((1, "clicked"), (3, "clicked"), (99, "clicked"), (4, "hovered")):
            self.tell("click", number, kind)
        self.tell("click", 4, "clicked", "let-me-in")
        self.assertEqual(self.next_line(self.icon), {"item": "stats", "token": "let-me-in"})
        self.tell("click", 4)
        self.assertEqual(self.next_line(self.icon), {"item": "stats", "token": ""}, "a token is used once")

    def test_it_ends_when_told(self):
        self.show()
        self.send(self.icon, {})
        self.assertEqual(self.icon.wait(5), 0)


if __name__ == "__main__":
    unittest.main()
