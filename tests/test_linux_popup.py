import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from natterpad.battery import Battery
from natterpad.popup import View, plain

if sys.platform == "linux":
    from natterpad.linux.popup import HelperPopup

_FAKE = """
import sys
print("ready", flush=True)
for line in sys.stdin:
    if "die" in line:
        sys.exit()
    with open(sys.argv[1], "a") as file:
        file.write(line)
"""


@unittest.skipUnless(sys.platform == "linux", "Linux only")
class HelperPopupTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name, "seen")

    def popup(self, code):
        popup = HelperPopup((sys.executable, "-c", code, str(self.path)))
        self.addCleanup(self.stop, popup)
        return popup

    def stop(self, popup):
        if popup._proc:
            popup._proc.kill()
            popup._proc.communicate()

    def seen(self, count):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            written = self.path.read_text() if self.path.exists() else ""
            lines = written.split("\n")[:-1]  # without one that is still being written
            if len(lines) >= count:
                break
            time.sleep(0.02)
        return [json.loads(line) for line in lines]

    def test_shows_and_hides(self):
        popup = self.popup(_FAKE)
        self.assertTrue(popup.start())
        popup.battery = Battery(60, False)
        popup.show(View((plain("it's\nhere"), ()), seconds=1.5))
        popup.hide()
        shown = {"cards": [[["it's\nhere", False, 1.0]], []], "listening": False, "seconds": 1.5,
                 "hop": False, "battery": [mock.ANY, ""]}
        self.assertEqual(self.seen(2), [shown, {}])

    def test_comes_back_after_its_helper_dies(self):
        popup = self.popup(_FAKE)
        popup.show(View((plain("die"),)))
        deadline = time.monotonic() + 5
        while (popup._proc is None or popup._proc.poll() is None) and time.monotonic() < deadline:
            time.sleep(0.02)
        popup.show(View((plain("again"),)))
        self.assertEqual(self.seen(1)[0]["cards"], [[["again", False, 1.0]]])

    def test_a_stuck_helper_is_replaced(self):
        popup = self.popup("import time; print('ready', flush=True); time.sleep(60)")
        self.assertTrue(popup.start())
        stuck = popup._proc
        with mock.patch("natterpad.linux.helper._STUCK_SECONDS", 0.2), \
                self.assertLogs("natterpad.linux.helper", "WARNING"):
            for _ in range(300):
                popup.show(View((plain("word " * 60),)))
            self.assertNotEqual(stuck.wait(5), 0)
            time.sleep(0.1)

    def test_a_desktop_that_cannot_show_it(self):
        popup = self.popup("import sys; sys.exit('no display')")
        with self.assertLogs("natterpad.linux.helper", "WARNING") as logs:
            self.assertFalse(popup.start())
            popup.show(View((plain("private words"),)))
            time.sleep(0.2)
            self.assertFalse(popup.start())
        self.assertEqual(len(logs.output), 1, "it is not tried again and again")
        self.assertNotIn("private", logs.output[0])


if __name__ == "__main__":
    unittest.main()
