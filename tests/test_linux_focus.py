"""Asking the desktop about the focused window."""
import shutil
import subprocess
import sys
import unittest
from unittest import mock

if sys.platform != "linux":
    raise unittest.SkipTest("Linux only")

from natterpad.linux import focus
from tests.private_bus import start_bus


class LookupTest(unittest.TestCase):
    def setUp(self):
        self.helper, self.now = focus._Helper(), 100.0
        for patcher in (mock.patch.object(focus, "_helper", self.helper),
                        mock.patch.object(focus.time, "monotonic", lambda: self.now)):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.desktop = focus.DesktopFocus()

    def answers(self, *answers):
        return mock.patch.object(self.helper, "_exchange", side_effect=answers)

    def test_questions_asked_together_share_a_lookup(self):
        with self.answers(("ptyxis", "1:a", 99.0), ("code", "2:b", 100.0)) as exchange:
            self.assertEqual((self.desktop.window(), self.desktop.last_activity()), ("1:a", 99.0))
            self.assertEqual(exchange.call_count, 1)
            self.now += focus._SAME_MOMENT
            self.assertEqual((self.desktop.window(), self.desktop.last_activity()), ("2:b", 100.0))

    def test_an_answer_that_was_on_its_way_when_asked_is_too_old(self):
        with self.answers(("code", "2:b", None)):
            self.helper._answer, self.helper._answered_at = ("ptyxis", "1:a", None), self.now + 0.3
            self.assertEqual(self.desktop.window(), "2:b", "the first lookup ended while this one waited for it")

    def test_the_title_is_asked_for_only_to_know_an_email(self):
        with mock.patch.object(self.helper, "_request", side_effect=lambda line: [
                "Firefox", "1:a", 0, "Mail - Sam - Outlook" if line == "title" else ""]) as request:
            self.desktop.window()
            request.assert_called_once_with("")
            self.assertTrue(self.desktop.in_email())
        self.assertNotIn("Sam", str(vars(self.helper)))

    def test_a_failed_lookup_is_not_shared(self):
        with self.answers(TimeoutError("no answer"), ("code", "2:b", None)), \
                self.assertLogs("natterpad.linux.focus", "WARNING"):
            self.assertIsNone(self.desktop.window())
            self.assertEqual((self.desktop.window(), self.desktop.last_activity()), ("2:b", None))

    def test_an_unknown_window_still_tells_when_a_key_was_used(self):
        with mock.patch.object(self.helper, "_request", side_effect=[[None, None, 2, ""], [None, None, 2, ""],
                                                                     ["code", "2:b", 0, ""]]), \
                self.assertLogs("natterpad.linux.focus", "WARNING") as logs:
            self.assertEqual((self.desktop.window(), self.desktop.last_activity()), (None, 98.0))
            self.assertFalse(self.desktop.in_email())
            self.now += 1
            self.assertEqual(self.desktop.window(), "2:b", "noticed at once when the desktop can tell again")
        self.assertEqual(len(logs.output), 2, "once each way")

    @unittest.skipUnless(shutil.which("dbus-daemon"), "needs dbus-daemon")
    def test_without_the_accessibility_service_the_helper_says_so_and_stays(self):
        environment = {"PATH": "/usr/bin:/bin", "DBUS_SESSION_BUS_ADDRESS": start_bus(self)}
        ended = subprocess.run([focus._SYSTEM_PYTHON, "-I", str(focus._LOOKUP)], input="\ntitle\n", env=environment,
                               capture_output=True, text=True, timeout=20)
        self.assertEqual((ended.returncode, ended.stdout), (0, '[null, null, null, ""]\n' * 2))


if __name__ == "__main__":
    unittest.main()
