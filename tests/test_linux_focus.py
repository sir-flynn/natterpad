"""Asking the desktop about the focused window."""
import sys
import unittest
from unittest import mock

if sys.platform != "linux":
    raise unittest.SkipTest("Linux only")

from natterpad.linux import focus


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
        with self.answers(focus._Answer("ptyxis", "1:a", 99.0), focus._Answer("code", "2:b", 100.0)) as exchange:
            self.assertEqual((self.desktop.window(), self.desktop.last_activity()), ("1:a", 99.0))
            self.assertEqual(exchange.call_count, 1)
            self.now += focus._SAME_MOMENT
            self.assertEqual((self.desktop.window(), self.desktop.last_activity()), ("2:b", 100.0))

    def test_an_answer_that_was_on_its_way_when_asked_is_too_old(self):
        with self.answers(focus._Answer("code", "2:b", None)):
            self.helper._answer, self.helper._answered_at = focus._Answer("ptyxis", "1:a", None), self.now + 0.3
            self.assertEqual(self.desktop.window(), "2:b", "the first lookup ended while this one waited for it")

    def test_a_failed_lookup_is_not_shared(self):
        with self.answers(TimeoutError("no answer"), focus._Answer("code", "2:b", None)), \
                self.assertLogs("natterpad.linux.focus", "WARNING"):
            self.assertIsNone(self.desktop.window())
            self.assertEqual((self.desktop.window(), self.desktop.last_activity()), ("2:b", None))


if __name__ == "__main__":
    unittest.main()
