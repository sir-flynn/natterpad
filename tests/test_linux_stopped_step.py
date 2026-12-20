"""Stopping Natterpad while a step of an update runs."""
import os
import signal
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

if sys.platform != "linux":
    raise unittest.SkipTest("Linux only")

from natterpad.linux.signals import ENDINGS, Interrupts, ignored
from natterpad.linux.steps import run


class StoppedStepTest(unittest.TestCase):
    def setUp(self):
        for ending in (*ENDINGS, signal.SIGTSTP):
            self.addCleanup(signal.signal, ending, signal.getsignal(ending))
        self.started = []
        start = subprocess.Popen

        def start_and_be_stopped(*args, **kwargs):
            """The worst moment: the program runs, but nobody has hold of it yet."""
            self.started.append(start(*args, **kwargs))
            self.addCleanup(self.started[-1].kill)
            os.kill(os.getpid(), signal.SIGTERM)
            return self.started[-1]

        patcher = mock.patch.object(subprocess, "Popen", side_effect=start_and_be_stopped)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_a_program_that_has_only_just_started_is_stopped_too(self):
        interrupts = Interrupts()
        with self.assertRaises(KeyboardInterrupt), interrupts.allowed():
            run(Path("/"), "sleep", "30")
        self.assertEqual(self.started[0].poll(), -signal.SIGKILL)

    def test_what_must_be_finished_is(self):
        with ignored():
            run(Path("/"), "sh", "-c", "kill -TERM $$; exit 0")  # it ignores them as well
        self.assertEqual(self.started[0].returncode, 0)


if __name__ == "__main__":
    unittest.main()
