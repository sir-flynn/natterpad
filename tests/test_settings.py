import contextlib
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from natterpad import cli, names, settings


class SettingsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        clean = {name: value for name, value in os.environ.items() if not name.startswith("NATTERPAD_")}
        home = dict.fromkeys(("APPDATA", "XDG_CONFIG_HOME", "HOME"), folder.name)
        patcher = mock.patch.dict(os.environ, {**clean, **home}, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_command(self, *arguments):
        output = io.StringIO()
        with mock.patch("sys.argv", ["natterpad", *arguments]), contextlib.redirect_stdout(output):
            cli.main()
        return output.getvalue()

    def refuse(self, *arguments):
        with self.assertRaises(SystemExit) as stopped, contextlib.redirect_stderr(io.StringIO()):
            self.run_command(*arguments)
        self.assertNotEqual(stopped.exception.code, 0)

    def test_keys_can_be_changed_and_reset(self):
        self.assertEqual(settings.keys(), ("F13", "F14"))
        self.assertIn("talk-key is now F15", self.run_command("settings", "set", "talk-key", "f15"))
        self.run_command("settings", "set", "cancel-key", "none")
        self.assertEqual(settings.keys(), ("F15", "none"))
        self.assertRegex(self.run_command("settings"), r"talk-key +F15")
        self.run_command("settings", "reset", "talk-key")
        self.assertEqual(settings.keys(), ("F13", "none"))
        self.run_command("settings", "reset")
        self.assertEqual(settings.keys(), ("F13", "F14"))

    def test_bad_values_are_refused(self):
        for name, value in (("talk-key", "A"), ("talk-key", "F14"), ("talk-key", "none"), ("talk-key", "F25"),
                            ("stats", "maybe"), ("device", "tpu"), ("model", " "), ("display", "modal"),
                            ("colour", "red")):
            with self.subTest(name=name, value=value):
                self.refuse("settings", "set", name, value)
        self.assertEqual(settings.saved(), {})

    def test_environment_wins(self):
        self.run_command("settings", "set", "stats", "on")
        with mock.patch.dict(os.environ, NATTERPAD_STATS="0", NATTERPAD_TALK_KEY="F20"):
            self.assertFalse(settings.is_on("stats"))
            self.assertEqual(settings.keys()[0], "F20")
            self.assertIn("no effect", self.run_command("settings", "set", "stats", "on"))

    def test_hand_edits_cannot_break_it(self):
        settings.config_dir().mkdir(parents=True, exist_ok=True)
        for text in ("{oops", "[]", "[" * 100_000, '{"talk-key": "Q", "cancel-key": 5}', '{"talk-key": null}'):
            with self.subTest(text), contextlib.redirect_stderr(io.StringIO()):
                settings.settings_file().write_text(text)
                self.assertEqual(settings.keys(), ("F13", "F14"))
        settings.settings_file().write_text('{"talk-key": "F14"}')
        with self.assertLogs("natterpad.settings", "WARNING"):
            self.assertEqual(settings.keys(), ("F14", "none"))

    def test_the_keyboard_key_never_shares_a_key(self):
        with mock.patch.dict(settings.SETTINGS, {"keyboard-key": settings._KEYBOARD_KEY}):
            self.assertEqual(settings.keyboard_key(), "none", "nobody has chosen one")
            for key in ("F13", "F14", "A", "Space"):
                self.refuse("settings", "set", "keyboard-key", key)
            self.run_command("settings", "set", "talk-key", "F15")
            self.refuse("settings", "set", "keyboard-key", "F13")  # the button of the keypad still sends it
            self.run_command("settings", "reset", "talk-key")
            self.run_command("settings", "set", "keyboard-key", "f9")
            self.assertEqual(settings.keyboard_key(), "F9")
            self.refuse("settings", "set", "talk-key", "F9")
            self.refuse("settings", "set", "cancel-key", "F9")
            self.assertEqual(settings.keys(), ("F13", "F14"))
            for name in ("talk-key", "cancel-key"):
                settings.settings_file().write_text(json.dumps({name: "F9", "keyboard-key": "F9"}))
                with self.subTest(name), self.assertLogs("natterpad.settings", "WARNING"):
                    settings._warn.cache_clear()
                    self.assertEqual(settings.keyboard_key(), "none")
                    self.assertIn("F9", settings.keys())

    def test_no_other_microphone_after_an_update_or_with_damaged_settings(self):
        with mock.patch.dict(settings.SETTINGS, {"keyboard-key": settings._KEYBOARD_KEY}):
            settings.config_dir().mkdir(parents=True, exist_ok=True)
            for text in ('{"talk-key": "F15"}', "{oops", '{"keyboard-key": 5}', '{"keyboard-key": null}'):
                with self.subTest(text), contextlib.redirect_stderr(io.StringIO()):
                    settings.settings_file().write_text(text)
                    self.assertEqual(settings.keyboard_key(), "none")

    def test_reset_cannot_give_both_keys_one_job(self):
        self.run_command("settings", "set", "talk-key", "F15")
        self.run_command("settings", "set", "cancel-key", "F13")
        self.refuse("settings", "reset", "talk-key")
        self.assertEqual(settings.keys(), ("F15", "F13"))
        self.run_command("settings", "set", "model", "base.en")

    def test_damaged_file_is_not_overwritten(self):
        settings.config_dir().mkdir(parents=True, exist_ok=True)
        settings.settings_file().write_text('{"model": "small.en",}')
        self.refuse("settings", "set", "stats", "off")
        self.refuse("settings", "reset", "stats")
        self.assertIn("small.en", settings.settings_file().read_text())
        self.run_command("settings", "reset")
        self.assertEqual(settings.saved(), {})

    def test_names(self):
        self.run_command("names", "add", "Mac", "Mini")
        self.run_command("names", "add", "Github")
        self.run_command("names", "remove", "youtube")
        self.assertEqual(names.load_names(), ("scOS", "WhatsApp", "Natterpad", "Mac Mini", "Github"))
        self.refuse("names", "remove", "youtube")
        self.refuse("names", "add", "#")
        with mock.patch("natterpad.names.os.replace", side_effect=OSError("disk full")):
            self.refuse("names", "add", "Claude")
        self.assertIn("Mac Mini", names.load_names())


if __name__ == "__main__":
    unittest.main()
