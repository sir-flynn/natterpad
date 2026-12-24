"""The file that tells the desktop who Natterpad is, in a temporary home."""
import configparser
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

if sys.platform != "linux":
    raise unittest.SkipTest("Linux only")

from natterpad.linux import desktop_entry, programs


class DesktopEntryTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name, "share")
        for patcher in (mock.patch.dict(os.environ, XDG_DATA_HOME=str(self.data)),
                        mock.patch.object(desktop_entry, "ROOT", Path("/opt/natterpad"))):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.path = self.data / "applications" / f"{programs.APP_ID}.desktop"

    def test_the_window_gets_a_name_and_an_icon(self):
        desktop_entry.add_entry()
        parser = configparser.ConfigParser(interpolation=None)
        parser.optionxform = str
        parser.read(self.path)
        entry = parser["Desktop Entry"]
        self.assertEqual((entry["Name"], entry["NoDisplay"]), ("Natterpad", "true"))
        self.assertIn(programs.APP_ID, entry["Exec"].split())
        with Image.open(entry["Icon"]) as icon:
            self.assertEqual(icon.size, (256, 256))
        self.assertEqual([path.name for path in self.path.parent.iterdir()], [self.path.name])

    def test_the_one_of_older_versions_goes(self):
        old = self.path.with_name("io.github.sir_flynn.natterpad.stats.desktop")
        old.parent.mkdir(parents=True)
        old.touch()
        desktop_entry.add_entry()
        self.assertTrue(self.path.exists())
        self.assertFalse(old.exists())

    def test_it_is_written_again_only_when_something_changed(self):
        desktop_entry.add_entry()
        with mock.patch.object(desktop_entry, "draw_app_icon") as draw:
            desktop_entry.add_entry()
            draw.assert_not_called()
            with mock.patch.object(desktop_entry, "VERSION", "9.9.9"):
                desktop_entry.add_entry()
            draw.assert_called_once()
        self.assertIn("9.9.9", self.path.read_text())

    def test_a_folder_with_odd_characters_is_left_alone(self):
        with mock.patch.object(desktop_entry, "ROOT", Path("/opt/my %f folder")), \
                self.assertLogs(desktop_entry.log, "WARNING"):
            desktop_entry.add_entry()
        self.assertFalse(self.data.exists())

    def test_a_failure_is_only_logged(self):
        self.data.write_text("a file, not a folder")
        with self.assertLogs("natterpad.linux.desktop_entry", "WARNING"):
            desktop_entry.add_entry()


if __name__ == "__main__":
    unittest.main()
