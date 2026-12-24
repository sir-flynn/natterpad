"""Which microphone was agreed to, and who is asked. In a temporary home."""
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from natterpad import consent, settings

_YETI, _HEADSET = consent.Microphone("alsa.yeti", "Yeti"), consent.Microphone("alsa.headset", "Headset")


class ConsentTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name, "home")
        for patcher in (mock.patch.object(settings, "config_dir", lambda: self.home),
                        mock.patch.object(consent, "VOICE_FILE", self.home / "voice.json"),
                        mock.patch.object(consent, "load_stats", lambda: {"days": self.days})):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.days = {}

    def test_a_microphone_is_told_of_once_before_it_is_used(self):
        for microphone in (_YETI, _HEADSET, _YETI):
            with self.assertRaises(consent.NewMicrophone) as news:
                consent.check(microphone)
            self.assertEqual(str(news.exception), f"Now using {microphone.name}. Hold again to talk.")
            consent.check(microphone)

    def test_the_chosen_one_is_used_without_being_told_of(self):
        consent.choose(_YETI)
        self.assertEqual(consent.chosen(), _YETI)
        consent.check(_YETI)
        consent.choose(None)
        self.assertIsNone(consent.chosen())
        with self.assertRaises(consent.NewMicrophone):
            consent.check(_HEADSET)

    def test_turning_the_key_off_also_forgets_the_chosen_one(self):
        consent.choose(_YETI)
        consent.forget()
        self.assertNotIn("Yeti", consent.microphone_file().read_text())

    @unittest.skipIf(sys.platform == "win32", "Windows has no such rights")
    def test_only_this_user_can_read_its_name(self):
        self.home.mkdir()
        leftover = consent.microphone_file().with_suffix(".tmp")
        leftover.touch(mode=0o666)
        consent.offer(_YETI)
        self.assertEqual(stat.S_IMODE(os.stat(consent.microphone_file()).st_mode), 0o600)

    @unittest.skipIf(sys.platform == "win32", "Windows lets only administrators make links")
    def test_a_planted_link_is_not_followed(self):
        self.home.mkdir()
        other = self.home / "other"
        other.write_text("mine")
        temporary = consent.microphone_file().with_suffix(".tmp")
        temporary.symlink_to(other)
        self.assertTrue(consent.offer(_YETI))
        self.assertEqual(other.read_text(), "mine")
        self.assertFalse(consent.microphone_file().is_symlink())
        self.assertEqual(consent.offered(), _YETI)
        temporary.symlink_to(other)
        with mock.patch.object(Path, "unlink"), self.assertLogs("natterpad.consent", "WARNING"):  # planted just after
            consent.note_keypad()
        self.assertEqual(other.read_text(), "mine")

    def test_a_yes_that_cannot_be_saved_changes_nothing(self):
        consent.offer(_YETI)
        before = consent.microphone_file().read_text()
        for error in (PermissionError, ValueError):
            with mock.patch.object(settings, "change", side_effect=error), self.assertRaises(error):
                consent.accept()
            self.assertIsNone(consent.agreed())
            self.assertEqual(json.loads(consent.microphone_file().read_text()), json.loads(before))
        self.assertEqual(settings.keyboard_key(), "none")

    def test_what_cannot_be_saved_is_not_agreed_to(self):
        with mock.patch("natterpad.files.os.replace", side_effect=PermissionError("Yeti")):
            for _ in range(2):
                with self.assertLogs("natterpad.consent", "WARNING") as logs, self.assertRaises(consent.NewMicrophone):
                    consent.check(_YETI)
                self.assertNotIn("Yeti", "".join(logs.output))

    def test_a_damaged_file_agrees_to_nothing(self):
        self.home.mkdir()
        for text in ("{oops", "[]", '{"agreed": "alsa.yeti"}', '{"agreed": ["alsa.yeti"]}', "[" * 100_000):
            consent.microphone_file().write_text(text)
            with self.subTest(text[:30]), self.assertRaises(consent.NewMicrophone):
                consent.check(_YETI)

    def test_the_question_comes_once(self):
        self.assertTrue(consent.offer(_YETI))
        self.assertEqual(consent.offered(), _YETI)
        self.assertFalse(consent.offer(_YETI), "closing the window is no answer")
        self.assertEqual(settings.keyboard_key(), "none")
        consent.forget()
        self.assertFalse(consent.offer(_HEADSET))

    def test_yes(self):
        consent.offer(_YETI)
        consent.accept()
        self.assertEqual(settings.keyboard_key(), "F9")
        consent.check(_YETI)
        self.assertIsNone(consent.offered())
        with self.assertRaises(consent.NewMicrophone):
            consent.check(_HEADSET)

    def test_no(self):
        consent.offer(_YETI)
        consent.decline()
        self.assertEqual(settings.keyboard_key(), "none")
        self.assertIsNone(consent.offered())
        self.assertNotIn("Yeti", consent.microphone_file().read_text())
        consent.accept()
        self.assertEqual(settings.keyboard_key(), "none", "a late click on an old picture")

    def test_who_is_never_asked(self):
        def used():
            self.days = {"2026-01-01": {}}

        for name, prepare in (("has a keypad", consent.note_keypad),
                              ("turned it off", lambda: settings.change("keyboard-key", "none")),
                              ("chose a key", lambda: settings.change("keyboard-key", "F8")),
                              ("has used Natterpad", used),
                              ("has a voice saved", lambda: (self.home / "voice.json").touch())):
            with self.subTest(name), tempfile.TemporaryDirectory() as home:
                self.home = Path(home)
                with mock.patch.object(consent, "VOICE_FILE", self.home / "voice.json"):
                    prepare()
                    self.assertFalse(consent.offer(_YETI))
                self.days = {}
        with mock.patch.dict(os.environ, NATTERPAD_KEYBOARD_KEY="F9"):
            self.assertFalse(consent.offer(_YETI), "chose it in the environment")
            with self.assertRaises(consent.NewMicrophone):
                consent.check(_YETI)

    def test_the_question_offers_a_key_that_is_free(self):
        settings.change("talk-key", "F9")
        settings.change("cancel-key", "F8")
        self.assertEqual(consent.suggested_key(), "F10")

    def test_turning_it_off_forgets_the_name(self):
        consent.offer(_YETI)
        consent.accept()
        consent.note_shortcut("F9", "Ctrl+J")
        self.assertEqual(consent.shortcut(), ("F9", "Ctrl+J"))
        consent.forget()
        self.assertEqual(json.loads(consent.microphone_file().read_text()), {"asked": True})

    def test_a_long_name_is_cut(self):
        self.assertEqual(len(consent.shorten("x" * 500)), 80)
        self.assertEqual(consent.shorten("Yeti"), "Yeti")


if __name__ == "__main__":
    unittest.main()
