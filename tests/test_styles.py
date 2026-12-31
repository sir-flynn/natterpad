import os
import stat
import sys
import tempfile
import threading
import unittest
from unittest import mock

from natterpad import styles
from natterpad.files import replace_file
from natterpad.settings import config_dir
from natterpad.styles import create_styles_file, load, parse, save, styles_file
from natterpad.writing_style import Style


class StylesTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patcher = mock.patch.dict(os.environ, dict.fromkeys(("APPDATA", "XDG_CONFIG_HOME", "HOME"), folder.name))
        patcher.start()
        self.addCleanup(patcher.stop)
        styles._parse_all.cache_clear()
        styles._warn.cache_clear()

    def write(self, data: bytes):
        styles_file().parent.mkdir(parents=True, exist_ok=True)
        styles_file().write_bytes(data)

    def test_none_without_a_file(self):
        with self.assertNoLogs("natterpad.styles"):
            self.assertEqual(load(), ())

    def test_the_users_file(self):
        self.write("# help\r\nWhatsApp = no full stop\r\n\r\n  WhatsApp,  Mum = No full stop,  end with xx \r\n"
                   .encode("utf-8-sig"))
        self.assertEqual(load(), (Style("WhatsApp", full_stop=False), Style("WhatsApp", "Mum", "xx", False)))
        self.write(b"WhatsApp, Mum = end with x\n")
        self.assertEqual(load(), (Style("WhatsApp", "Mum", "x"),), "a change is used from the next phrase")

    def test_what_a_line_can_hold(self):
        for line, expected in (("WhatsApp, Smith, Jo = end with See ya",
                                Style("WhatsApp", "Smith, Jo", "See ya")),
                               ("WhatsApp,A=B=no full stop", Style("WhatsApp", "A=B", full_stop=False)),
                               ("WhatsApp, Sam = Full  stop", Style("WhatsApp", "Sam")),
                               ("WhatsApp, Mum = full stop, end with xx", Style("WhatsApp", "Mum", "xx")),
                               ("WhatsApp, 🏠 = end with xx", Style("WhatsApp", "🏠", "xx")),
                               ("WhatsApp, group Family = end with x  x", Style("WhatsApp", "group Family", "x x"))):
            with self.subTest(line):
                self.assertEqual(parse(line), expected)

    def test_lines_that_are_refused(self):
        for line in ("WhatsApp", "WhatsApp = ", "= no full stop", ", Mum = end with xx", "WhatsApp, = no full stop",
                     "WhatsApp, \u200e = end with xx", "WhatsApp = end with xx", "WhatsApp = no full stop, end with xx",
                     "WhatsApp, Mum = end with", "WhatsApp, Mum = end with xx, end with x", "WhatsApp, Mum = shout",
                     "WhatsApp, Sam = full stop, no full stop",
                     "WhatsApp, Mum = end with :)", "WhatsApp, Mum = end with 🙂", "WhatsApp, Mum = end with é",
                     "WhatsApp, Mum = end with x.", "WhatsApp, Mum = end with xx!!",
                     "WhatsApp, Mum = end with 12345678901"):
            with self.subTest(line), self.assertRaises(ValueError):
                parse(line)

    def test_a_bad_line_is_told_without_what_is_in_it(self):
        self.write(b"WhatsApp = no full stop\nWhatsApp, Mum = end with :)\n")
        with self.assertLogs("natterpad.styles", "WARNING") as logs:
            for _ in range(3):
                self.assertEqual(load(), (Style("WhatsApp", full_stop=False),))
        self.assertEqual(len(logs.output), 1)
        self.assertIn("line 2", logs.output[0])
        self.assertNotIn("Mum", logs.output[0])

    def test_none_if_the_file_cannot_be_read(self):
        self.write(b"WhatsApp = no full stop\n\xff\xfe\x00")
        with self.assertLogs("natterpad.styles", "WARNING") as logs:
            for _ in range(3):
                self.assertEqual(load(), ())
        self.assertEqual(len(logs.output), 1)

    def test_the_new_file_has_only_examples(self):
        path = create_styles_file()
        self.assertEqual(load(), ())
        if sys.platform != "win32":
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        for line in path.read_text().splitlines()[2:]:
            parse(line.removeprefix("# "))
        self.write(b"WhatsApp = no full stop\n")
        self.assertEqual(create_styles_file().read_bytes(), b"WhatsApp = no full stop\n", "it is never replaced")

    @unittest.skipIf(sys.platform == "win32", "links need more rights there")
    def test_a_link_to_a_file_that_is_not_there_yet(self):
        target = config_dir().parent / "dotfiles" / "styles.txt"
        config_dir().mkdir(parents=True, exist_ok=True)
        styles_file().symlink_to(target)
        create_styles_file()
        self.assertTrue(styles_file().is_symlink())
        self.assertIn("# WhatsApp, Mum", target.read_text())

    def test_the_examples_never_replace_a_style_that_is_saved_meanwhile(self):
        saving = threading.Thread(target=save, args=(Style("WhatsApp", "Mum", "xx"),))

        def replace(path, text, *mode):
            if not saving.ident:  # the examples are about to be written
                saving.start()
                saving.join(0.3)
            replace_file(path, text, *mode)
        with mock.patch.object(styles, "replace_file", replace):
            create_styles_file()
            saving.join(10)
        self.assertEqual(load(), (Style("WhatsApp", "Mum", "xx"),))


if __name__ == "__main__":
    unittest.main()
