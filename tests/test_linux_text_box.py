"""Asking what the text box in use is called, without ever waiting long for it."""
import json
import os
import sys
import threading
import time
import unittest
from unittest import mock

if sys.platform != "linux":
    raise unittest.SkipTest("Linux only")

from natterpad.linux import text_box

_SOON = 10  # seconds for what should happen at once, on a busy computer


class FakeLookup:
    """Answers each question with the next name, or not before release() if that is None. Then it ends."""

    def __init__(self, *names):
        questions, self.stdin = os.pipe()
        self.stdout, answers = os.pipe()
        self.stdin, self.stdout = os.fdopen(self.stdin, "w", buffering=1), os.fdopen(self.stdout)
        self.asked, self.killed, self.wait = [], False, lambda: None
        self._late = threading.Event()
        self.release = self._late.set
        threading.Thread(target=self._run, args=(os.fdopen(questions), os.fdopen(answers, "w"), names)).start()

    def _run(self, questions, answers, names):
        with questions, answers:
            for name in names:
                self.asked.append(questions.readline())
                if name is None:
                    self._late.wait(_SOON)
                    name = "Type a message to Sam"
                print(json.dumps(["Brave Browser", "1:a", None, name]), file=answers, flush=True)
            answers.close()
            questions.read()

    def kill(self):
        self.killed = True

    def close(self):
        self.release()
        self.stdin.close()
        self.stdout.close()


class TextBoxTest(unittest.TestCase):
    def lookups(self, *lookups):
        for lookup in lookups:
            self.addCleanup(lookup.close)
        self.start = mock.Mock(side_effect=lookups)
        return text_box.TextBox(self.start)

    def patient(self):
        patcher = mock.patch.object(text_box, "_SECONDS", _SOON)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_one_process_answers_every_question(self):
        self.patient()
        lookup = FakeLookup("Type a message to Mum", "")
        box = self.lookups(lookup)
        self.start.assert_not_called()
        self.assertEqual([box.name(), box.name()], ["Type a message to Mum", ""])
        self.assertEqual((self.start.call_count, lookup.asked), (1, ["box\n"] * 2))
        self.assertNotIn("Mum", str(vars(box)))

    def test_a_slow_answer_is_unknown_and_never_taken_for_the_next(self):
        lookup = FakeLookup(None, "Type a message to Mum")
        box = self.lookups(lookup)
        began = time.monotonic()
        with self.assertNoLogs("natterpad.linux.text_box"):
            self.assertEqual([box.name(), box.name()], ["", ""])
        self.assertLess(time.monotonic() - began, 1)
        self.assertEqual(lookup.asked, ["box\n"], "questions must not pile up")
        self.patient()
        lookup.release()
        self.assertEqual(box.name(), "Type a message to Mum")
        self.assertFalse(lookup.killed)

    def test_nobody_waits_long_for_somebody_elses_question(self):
        box = self.lookups()
        with box._lock:
            self.assertEqual(box.name(), "")

    def test_a_process_that_ended_is_started_again(self):
        self.patient()
        box = self.lookups(ended := FakeLookup(), FakeLookup("Type a message to Mum"))
        with self.assertLogs("natterpad.linux.text_box", "WARNING"):
            self.assertEqual(box.name(), "")
        self.assertTrue(ended.killed)
        self.assertEqual(box.name(), "Type a message to Mum")


if __name__ == "__main__":
    unittest.main()
