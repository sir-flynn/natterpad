"""Mac decisions that need no Mac, so they are tested on every platform with the files they use."""
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

if sys.platform == "win32":
    raise unittest.SkipTest("needs file locks")

from natterpad import settings
from natterpad.macos import instance
from natterpad.macos.battery import ask
from natterpad.macos.key_codes import CODES, TAB, leaves_text_alone
from natterpad.macos.privacy_pages import control_page

_HOLD_LOCK = "import sys, time; from pathlib import Path; from natterpad.macos import instance; " \
    "instance.LOCK_FILE = Path(sys.argv[1]); held = instance.Instance(); print(held.claim(False), flush=True); time.sleep(60)"


class KeyCodeTest(unittest.TestCase):
    def test_every_allowed_key_has_its_own_code(self):
        self.assertEqual(len(set(CODES.values())), len(CODES))
        self.assertEqual((CODES["F13"], CODES["F14"], CODES["none"]), (105, 107, None))

    def test_switching_windows_is_not_an_edit(self):
        self.assertTrue(leaves_text_alone(0x48, command=False, control=False), "volume")
        self.assertTrue(leaves_text_alone(TAB, command=True, control=False))
        self.assertTrue(leaves_text_alone(0x7B, command=False, control=True))
        self.assertFalse(leaves_text_alone(TAB, command=False, control=False))
        self.assertFalse(leaves_text_alone(0x7B, command=False, control=False))
        self.assertFalse(leaves_text_alone(0x09, command=True, control=False), "Command+V pastes")


class PrivacyPageTest(unittest.TestCase):
    def test_name_follows_the_macos_version(self):
        for version, page in (("14.0", "Accessibility"), ("26.6.2", "Accessibility"),
                              ("27", "Device Control and Data Access"), ("27.2.1", "Device Control and Data Access"),
                              ("27.3", "System & App Protection Override"), ("28.0", "System & App Protection Override")):
            self.assertEqual(control_page(version), page, version)


class NotYetTest(unittest.TestCase):
    def test_what_the_mac_lacks_is_said_plainly(self):
        with mock.patch.object(settings, "MACOS", True), self.assertRaisesRegex(ValueError, "not on the Mac yet"):
            settings.SETTINGS["display"].parse("popup")
        self.assertEqual(settings.SETTINGS["display"].parse("live"), "live")
        with self.assertRaisesRegex(OSError, "not on the Mac yet"):
            ask()


class InstanceTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name, "running.lock")
        patcher = mock.patch.object(instance, "LOCK_FILE", self.path)
        patcher.start()
        self.addCleanup(patcher.stop)

    def start_another(self):
        other = subprocess.Popen([sys.executable, "-c", _HOLD_LOCK, str(self.path)], stdout=subprocess.PIPE, text=True)
        self.addCleanup(other.stdout.close)
        self.addCleanup(other.wait)
        self.addCleanup(other.kill)
        self.assertEqual(other.stdout.readline().strip(), "True")
        return other

    def test_only_one_runs_and_it_can_be_stopped(self):
        other = self.start_another()
        second = instance.Instance()
        self.addCleanup(second.close)
        self.assertFalse(second.claim(wait=False))
        self.assertTrue(instance.stop_running())
        self.assertEqual(other.wait(timeout=5), -signal.SIGTERM)
        self.assertTrue(second.claim(wait=False))

    def test_stopping_nothing_succeeds_at_once(self):
        started = time.monotonic()
        self.assertTrue(instance.stop_running())
        self.assertLess(time.monotonic() - started, 1)

    def test_an_old_number_in_the_file_is_not_signalled(self):
        self.path.write_text("1")
        with mock.patch("os.kill") as kill:
            self.assertTrue(instance.stop_running())
        kill.assert_not_called()


if __name__ == "__main__":
    unittest.main()
