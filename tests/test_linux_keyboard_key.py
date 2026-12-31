"""The app's side of the key that the desktop watches, with a pretend helper."""
import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

if sys.platform != "linux":
    raise unittest.SkipTest("Linux only")

from natterpad import consent, settings
from natterpad.linux import helper, keyboard_key, question
from natterpad.linux.other_input import HelperOtherInput

_HELPER = """
import sys
print("ready", flush=True)
print('{"event": "press"}', flush=True)
"""


class KeyboardKeyTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.helper = mock.Mock(**{"start.return_value": True})
        timer = mock.patch.object(keyboard_key.threading, "Timer")
        for patcher in (mock.patch.object(settings, "config_dir", lambda: Path(folder.name)),
                        mock.patch.object(keyboard_key, "Helper", return_value=self.helper)):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.timer = timer.start()
        self.addCleanup(timer.stop)
        self.press, self.release, self.tray, self.say = (mock.Mock() for _ in range(4))
        self.others = HelperOtherInput()
        self.key = keyboard_key.KeyboardKey(self.press, self.release, self.tray, self.say, self.others)

    def choose(self, key="F9"):
        settings.change("keyboard-key", key)
        self.key.follow_setting()

    def hear(self, event, **more):
        self.key._hear(json.dumps({"event": event, **more}))

    def sent(self):
        return [call.args[0] for call in self.helper.send.call_args_list]

    def test_nothing_is_started_while_the_key_is_off(self):
        self.key.start()
        self.helper.start.assert_not_called()
        self.assertEqual(self.sent(), [{}])

    def test_choosing_a_key_lets_the_desktop_ask(self):
        self.choose()
        self.assertEqual(self.sent(), [{"key": "F9", "ask": True}])
        self.hear("key", key="F9", name="Ctrl+J")
        self.tray.change.assert_called_with(keyboard_key="Ctrl+J")
        self.say.assert_called_once_with("Hold Ctrl+J to talk.")
        self.assertEqual(consent.shortcut(), ("F9", "Ctrl+J"))

    def test_the_desktop_never_asks_at_login(self):
        settings.change("keyboard-key", "F9")
        self.key.start()
        self.assertEqual(self.sent(), [])
        self.assertIn("choose Off", self.say.call_args.args[0])
        consent.note_shortcut("F9", "F9")
        self.key.start()
        self.assertEqual(self.sent(), [{"key": "F9", "ask": False}])

    def test_a_key_from_the_environment_is_asked_for_once(self):
        with mock.patch.dict("os.environ", NATTERPAD_KEYBOARD_KEY="F8"):
            self.key.start()
            self.assertEqual(self.sent(), [{"key": "F8", "ask": True}])
            with self.assertLogs(keyboard_key.log, "WARNING"):
                self.hear("closed", key="F8", why="refused")
                self.key.start()
        self.assertEqual(len(self.sent()), 1)
        self.assertIn("NATTERPAD_KEYBOARD_KEY", self.say.call_args.args[0])

    def test_a_no_turns_the_key_off(self):
        self.choose()
        with self.assertLogs(keyboard_key.log, "WARNING"):
            self.hear("closed", key="F9", why="refused")
        self.assertEqual(settings.keyboard_key(), "none")
        self.assertIn("off again", self.say.call_args.args[0])

    def test_without_a_portal_it_says_so(self):
        self.helper.start.return_value = False
        with self.assertLogs(keyboard_key.log, "WARNING"):
            self.choose()
        self.assertIn("GlobalShortcuts portal", self.say.call_args.args[0])
        self.timer.assert_not_called()

    def test_whatever_happens_the_phrase_ends(self):
        self.choose()
        self.hear("key", key="F9", name="F9")
        for name, happen in (("release", lambda: self.hear("release")),
                             ("the portal has gone", lambda: self.hear("closed", key="F9", why="lost")),
                             ("the helper has ended", self.key._ended),
                             ("nonsense", lambda: self.key._hear("oops")),
                             ("off", lambda: self.choose("none"))):
            self.hear("press")
            self.release.reset_mock()
            with self.subTest(name):
                happen()
                self.release.assert_called()
        self.assertEqual(self.sent()[-1], {})
        self.assertIsNone(consent.shortcut())

    def test_it_comes_back_by_itself_without_asking(self):
        self.choose()
        self.hear("key", key="F9", name="F9")
        with self.assertLogs(keyboard_key.log, "WARNING") as logs:
            self.hear("closed", key="F9", why="lost")
            for _ in range(2):
                self.timer.call_args.args[1]()
                self.assertEqual(self.sent()[-1], {"key": "F9", "ask": False})
                self.hear("closed", key="F9", why="missing")
        self.assertEqual(len(logs.output), 1)
        self.hear("key", key="F9", name="F9")
        self.helper.send.reset_mock()
        self.timer.call_args.args[1]()
        self.assertEqual(self.sent(), [], "it works again")

    def test_it_stops_trying_and_says_so(self):
        """Whatever goes wrong in turn, as the desktop could open its window each time."""
        for reasons in (["slow"] * 9, ["lost"] * 9, ["missing"] * 9, ["unknown"] * 9, ["slow", "missing"] * 9,
                        ["lost", "slow"] * 9):
            self.setUp()
            settings.change("keyboard-key", "F9")
            consent.note_shortcut("F9", "F9")
            self.key.start()
            with self.subTest(reasons), self.assertLogs(keyboard_key.log, "WARNING") as logs:
                for number, why in enumerate(reasons, 1):
                    self.say.assert_not_called()
                    self.hear("closed", key="F9", why=why)
                    if self.timer.call_count < number:
                        break
                    self.timer.call_args.args[1]()
                self.assertEqual([call.args[0] for call in self.timer.call_args_list], [10, 20, 40])
                self.assertEqual(len(self.sent()), 4)
                self.say.assert_called_once()
                self.assertEqual(len(logs.output), 2)
                self.assertEqual(consent.shortcut(), ("F9", "F9"), "for the next login")

    def test_a_desktop_that_does_not_know_natterpad(self):
        self.choose()
        with self.assertLogs(keyboard_key.log, "WARNING") as logs:
            self.hear("unregistered", error="Failed")
            self.hear("closed", key="F9", why="unknown")
        self.assertIn("Failed", logs.output[0])
        self.assertIn("doesn't know Natterpad", self.say.call_args.args[0])
        self.assertEqual(settings.keyboard_key(), "F9")

    def test_news_of_the_last_key_is_not_about_this_one(self):
        self.choose()
        self.choose("F8")
        self.hear("key", key="F9", name="F9")
        self.hear("closed", key="F9", why="refused")
        self.assertIsNone(consent.shortcut())
        self.assertEqual(settings.keyboard_key(), "F8")

    def test_the_helper_is_asked_what_else_was_used(self):
        self.others.watch(120)
        self.choose()
        self.others.watch(120)
        self.assertIsNone(self.others.last_used())
        self.hear("key", key="F9", name="F9")
        self.assertTrue(self.others.works)
        self.assertIsNone(self.others.last_used())
        self.assertEqual(self.sent(), [{"key": "F9", "ask": True}], "nothing is asked before it is needed")
        self.others.watch(120)
        self.answer_with(12.5)
        self.assertEqual([self.others.last_used(), self.others.last_used()], [12.5, 12.5])
        self.assertEqual(self.sent()[1:], [{"watch": 120}, {"others": 1}, {"others": 2}])
        self.answer_with(None)
        self.assertEqual([self.others.last_used(), self.others.last_used()], [None, None])
        self.assertEqual(len(self.sent()), 5, "it stays uncertain, so it is asked once")

    def answer_with(self, at):
        def send(request):
            if "others" in request:
                self.hear("others", number=request["others"] - 1, at=99.0)  # an answer that came too late
                self.hear("others", number=request["others"], at=at)
        self.helper.send.side_effect = send

    def test_nothing_is_certain_once_the_helper_has_gone(self):
        def thread(happen):
            """Of its own, as the news comes while the question waits for its answer."""
            threading.Thread(target=happen).start()

        for happen in (self.key._ended, lambda: self.hear("closed", key="F9", why="lost"), lambda: self.choose("none")):
            self.choose()
            self.hear("key", key="F9", name="F9")
            self.others.watch(120)
            self.helper.send.side_effect = lambda request, happen=happen: "others" in request and thread(happen)
            self.assertIsNone(self.others.last_used())
            self.assertFalse(self.others.works)
            self.others.watch(120)
            self.assertIsNone(self.others.last_used())

    def test_a_combination_cannot_be_told_from_other_keys(self):
        self.choose()
        for name, works in (("Ctrl+J", False), ("Shift+Control+F8", False), ("F7", True), ("+", True)):
            self.hear("key", key="F9", name=name)
            self.assertEqual(self.others.works, works, name)

    def test_a_helper_that_dies_mid_phrase_is_noticed(self):
        heard, ended = mock.Mock(), mock.Mock()
        self.assertTrue(helper.Helper("test", (helper.SYSTEM_PYTHON, "-Ic", _HELPER), heard, ended).start())
        deadline = time.monotonic() + 5
        while not ended.called and time.monotonic() < deadline:
            time.sleep(0.01)
        heard.assert_called_once_with('{"event": "press"}\n')
        ended.assert_called_once()


class QuestionTest(unittest.TestCase):
    def ask(self, connected=False, microphone=consent.Microphone("yeti", "Yeti"), offers=True, window=True):
        tell = mock.Mock()
        with mock.patch.multiple(question, is_connected=lambda: connected, find_default=lambda: microphone), \
                mock.patch.object(consent, "offer", return_value=offers), \
                mock.patch.object(consent, "suggested_key", return_value="F9"), \
                mock.patch.object(consent, "note_keypad") as note, \
                mock.patch.object(question.programs, "has_window", return_value=window), \
                mock.patch.object(question.programs, "open_window") as opened:
            question.ask_once(tell)
        self.assertEqual(note.called, connected)
        return opened.called, tell.called

    def test_who_is_asked(self):
        self.assertEqual(self.ask(), (True, False))
        self.assertEqual(self.ask(window=False), (False, True))
        for others in (dict(connected=True), dict(microphone=None), dict(offers=False)):
            self.assertEqual(self.ask(**others), (False, False))


if __name__ == "__main__":
    unittest.main()
