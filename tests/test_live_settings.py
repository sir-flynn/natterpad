"""Settings that change while the app runs."""
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from natterpad import settings
from natterpad.name_matcher import spell_names
from natterpad.names import add
from natterpad.sessions import Sessions
from natterpad.settings_watch import check

if sys.platform == "linux":
    from evdev import ecodes as e

    from natterpad.linux import app
    from natterpad.linux.keypad import Keypad


class SettingsCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patcher = mock.patch.dict(os.environ, dict.fromkeys(("APPDATA", "XDG_CONFIG_HOME", "HOME"), folder.name))
        patcher.start()
        self.addCleanup(patcher.stop)


class LiveSettingsTest(SettingsCase):
    def test_names_are_used_at_once(self):
        self.assertEqual(spell_names("ask acme"), "ask acme")
        add("ACME")
        self.assertEqual(spell_names("ask acme"), "ask ACME")

    def test_a_bad_value_is_mentioned_once(self):
        settings.config_dir().mkdir(parents=True, exist_ok=True)
        with self.assertLogs("natterpad.settings", "WARNING") as logs:
            settings.settings_file().write_text('{"stats": "perhaps"}')
            for _ in range(5):
                self.assertTrue(settings.is_on("stats"))
        # A watcher left by another test may also read the file while it is still empty, and say so.
        self.assertEqual(len([line for line in logs.output if "ignoring stats" in line]), 1)

    def test_a_damaged_file_changes_nothing(self):
        settings.change("talk-key", "F15")
        self.assertEqual(settings.get("talk-key"), "F15")
        with self.assertLogs("natterpad.settings", "WARNING"):  # first, as a watcher left by another test may read it
            settings.settings_file().write_text('{"talk-key": "F15",}')
            self.assertEqual(settings.get("talk-key"), "F15")

    @unittest.skipIf(sys.platform == "darwin", "no pop-up there yet")
    def test_a_release_goes_to_the_session_that_was_pressed(self):
        settings.change("display", "live")
        live, popup = mock.Mock(busy=False), mock.Mock(busy=False)
        sessions = Sessions(live, popup)
        sessions.press()
        settings.change("display", "popup")
        self.assertTrue(sessions.choose())  # the phrase ended early, with the key still held
        sessions.release()
        live.release.assert_called_once()
        popup.release.assert_not_called()

    def test_a_change_is_tried_until_it_is_accepted(self):
        answers = iter([False, True])
        used = ["on"]
        settings.change("stats", "off")
        used = check(("stats",), used, lambda: next(answers))
        self.assertEqual(used, ["on"])
        used = check(("stats",), used, lambda: next(answers))
        self.assertEqual(used, ["off"])
        self.assertEqual(check(("stats",), used, self.fail), ["off"])

    @unittest.skipIf(sys.platform == "darwin", "no pop-up there yet")
    def test_the_display_changes_only_between_phrases(self):
        live, popup = SimpleNamespace(busy=True), SimpleNamespace(busy=False)
        settings.change("display", "live")
        sessions = Sessions(live, popup)
        settings.change("display", "popup")
        self.assertFalse(sessions.choose())
        self.assertIs(sessions.current, live)
        live.busy = False
        self.assertTrue(sessions.choose())
        self.assertIs(sessions.current, popup)
        self.assertIs(Sessions(live, popup, lambda: False).current, live, "this desktop can't show it")


@unittest.skipUnless(sys.platform == "linux", "Linux only")
class LinuxTest(SettingsCase):
    def test_the_keypad_changes_keys_without_sticking_one(self):
        seen = []
        keypad = Keypad(mock.Mock(), mock.Mock(), lambda: seen.append("press"), lambda: seen.append("release"),
                        lambda: seen.append("cancel"), lambda: None, self.fail)
        self.assertTrue(keypad._handle_key(e.KEY_F13, 1))
        settings.change("talk-key", "F15")
        self.assertTrue(keypad._handle_key(e.KEY_F13, 0), "the held key still ends its phrase")
        self.assertFalse(keypad._handle_key(e.KEY_F13, 1))
        keypad._held.add(e.KEY_F15)  # it was passed on before it became the talk key
        self.assertFalse(keypad._handle_key(e.KEY_F15, 0))
        keypad._held.clear()
        self.assertTrue(keypad._handle_key(e.KEY_F15, 1))
        self.assertEqual(seen, ["press", "release", "press"])

    def test_a_held_cancel_key_stays_the_cancel_key(self):
        keypad = Keypad(mock.Mock(), mock.Mock(), self.fail, self.fail, lambda: None, self.fail, self.fail)
        self.assertTrue(keypad._handle_key(e.KEY_F14, 1))
        settings.change("cancel-key", "F16")
        self.assertTrue(keypad._handle_key(e.KEY_F14, 2))
        self.assertTrue(keypad._handle_key(e.KEY_F14, 0))
        self.assertFalse(keypad._handle_key(e.KEY_F14, 1))

    def test_confirm_is_kept_back_only_for_a_phrase(self):
        for kept in (True, False):
            keypad = Keypad(mock.Mock(), mock.Mock(), self.fail, self.fail, self.fail, self.fail, lambda: kept)
            self.assertEqual([keypad._handle_key(e.KEY_ENTER, value) for value in (1, 2, 0)], [kept] * 3)
        keypad = Keypad(mock.Mock(), mock.Mock(), self.fail, self.fail, self.fail, self.fail, self.fail)
        keypad._held.add(e.KEY_LEFTSHIFT)
        self.assertFalse(keypad._handle_key(e.KEY_ENTER, 1), "Shift+Enter starts a new line")

    def test_a_bad_model_keeps_the_old_one(self):
        transcriber, sessions, popup, tray = (mock.Mock() for _ in range(4))
        with mock.patch.object(app, "load_model", side_effect=RuntimeError("no such model")), \
                self.assertLogs("natterpad", "ERROR"):
            self.assertTrue(app.change_model(transcriber, sessions, popup, tray))
        transcriber.use.assert_not_called()
        popup.show.assert_called_once()
        self.assertEqual(tray.change.call_args.kwargs["loading"], "", "it is ready again")

    def test_a_good_model_ends_the_problem_with_a_bad_one(self):
        transcriber, sessions, popup, tray = (mock.Mock() for _ in range(4))
        model = mock.Mock(**{"model.device": "cpu"})
        with mock.patch.object(app, "load_model", return_value=model):
            self.assertTrue(app.change_model(transcriber, sessions, popup, tray))
        transcriber.use.assert_called_once_with(model)
        tray.change.assert_called_with(loading="", ready="Ready on the CPU", problem="")


if __name__ == "__main__":
    unittest.main()
