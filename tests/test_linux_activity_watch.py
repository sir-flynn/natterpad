"""The real helper on a bus of its own tells whether anything but the talk key was used, on a pretend GNOME."""
import json
import signal
import time
import unittest

from tests import test_linux_shortcut_portal


class ActivityWatchTest(test_linux_shortcut_portal.PortalCase):
    def setUp(self):
        super().setUp()
        self.use()
        self.number = 0

    def watch(self, seconds=60):
        self.tell("use")  # a key of our own
        self.used_at = time.monotonic()
        self.send(self.helper, {"watch": seconds})
        time.sleep(0.06)

    def others(self):
        """When anything else was last used, as the helper says."""
        self.number += 1
        self.send(self.helper, {"others": self.number})
        while (news := self.next_line(self.helper))["event"] in ("press", "release"):
            pass
        self.assertEqual((news["event"], news["number"]), ("others", self.number))
        return news["at"]

    def assert_only_the_talk_key(self):
        self.assertAlmostEqual(self.others(), self.used_at, delta=0.03)

    def test_only_the_talk_key(self):
        self.watch()
        self.assert_only_the_talk_key()
        self.tell("talk", True, False)
        self.assert_only_the_talk_key()
        self.tell("talk", True, True, True, True, False)
        self.assert_only_the_talk_key()

    def test_another_key_or_the_mouse(self):
        for name, commands in (("before", (("use",), ("talk", True, False))),
                               ("while it is held", (("talk", True), ("use",), ("talk", True, False))),
                               ("after", (("talk", True, False), ("use",))),
                               ("alone", (("use",),))):
            with self.subTest(name):
                self.watch()
                for command in commands:
                    self.tell(*command)
                    time.sleep(0.03)
                self.assertIsNone(self.others())
        self.watch()
        self.assert_only_the_talk_key()

    def test_a_desktop_that_hangs(self):
        self.watch()
        self.tell("hang", 0.15)
        self.assertIsNone(self.others())

    def test_a_helper_that_is_held_up(self):
        """All it finds then is one activity and a signal of the talk key, as if nothing else had been used."""
        self.watch()
        self.helper.send_signal(signal.SIGSTOP)
        self.addCleanup(self.helper.send_signal, signal.SIGCONT)
        self.tell("use")
        time.sleep(0.2)
        self.tell("use")
        self.tell("key", "talk-F9", True, "", False, int(1000 * time.monotonic()))
        self.helper.send_signal(signal.SIGCONT)
        self.assertIsNone(self.others())

    def test_nothing_is_asked_once_the_key_is_off(self):
        self.watch()
        self.assertGreater(self.questions_in(0.2), 0)
        self.send(self.helper, {})
        time.sleep(0.1)
        self.assertEqual(self.questions_in(0.2), 0)

    def questions_in(self, seconds):
        before = self.tell("count_questions")[-1]["questions"]
        time.sleep(seconds)
        return self.tell("count_questions")[-1]["questions"] - before

    def test_without_a_watch_or_after_its_time(self):
        self.assertIsNone(self.others())
        self.watch(0.2)
        self.assert_only_the_talk_key()
        time.sleep(0.2)
        self.assertIsNone(self.others())

    def test_our_own_next_keys_end_it(self):
        self.watch()
        self.tell("use")
        self.assertIsNone(self.others())

    def test_several_lines_at_once(self):
        """Only the last key matters, but every question is answered."""
        lines = [{"key": "F8", "ask": True}, {"watch": 60}, {"others": 7}, {"key": "F7", "ask": True}, {"others": 8}]
        self.helper.stdin.write(b"".join(json.dumps(line).encode() + b"\n" for line in lines))
        answers = [self.next_line(self.helper) for _ in range(2)]
        self.assertEqual(sorted(answer["number"] for answer in answers), [7, 8])
        while "bind" not in (news := self.next_line(self.desktop)):
            pass
        self.assertEqual(news["bind"][0][0], "talk-F7")


if __name__ == "__main__":
    unittest.main()
