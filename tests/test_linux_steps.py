"""The parts of `natterpad update` that a whole update can't show."""
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from natterpad.updates.errors import UpdateError

if sys.platform == "linux":
    from natterpad.linux import git
    from natterpad.linux.signals import ENDINGS, Interrupts, ignored


@unittest.skipUnless(sys.platform == "linux", "Linux only")
class InterruptsTest(unittest.TestCase):
    def setUp(self):
        for number in (*ENDINGS, signal.SIGTSTP):
            self.addCleanup(signal.signal, number, signal.getsignal(number))
        self.interrupts = Interrupts()

    def interrupt(self):
        os.kill(os.getpid(), signal.SIGINT)
        time.sleep(0.01)

    def test_before_anything_changes_it_stops_at_once_and_only_once(self):
        with self.assertRaises(KeyboardInterrupt):
            self.interrupt()
        for ending in ENDINGS:
            os.kill(os.getpid(), ending)

    def test_a_held_one_waits_for_the_next_step_that_allows_it(self):
        self.interrupts.hold()
        with self.interrupts.allowed():
            pass
        self.interrupt()
        steps = []
        with self.assertRaises(KeyboardInterrupt), self.interrupts.allowed():
            steps.append("not reached")
        self.assertEqual(steps, [])
        self.interrupt()

    def test_after_the_last_step_it_no_longer_matters(self):
        self.interrupts.hold()
        with self.interrupts.allowed():
            pass
        self.interrupt()
        with ignored():
            self.interrupt()
        self.interrupt()


@unittest.skipUnless(sys.platform == "linux", "Linux only")
class GitTest(unittest.TestCase):
    def test_a_server_that_never_finishes_connecting_is_given_up(self):
        with tempfile.TemporaryDirectory() as folder, socket.create_server(("127.0.0.1", 0)) as silent:
            subprocess.run(["git", "init", "--quiet", folder], check=True)
            with mock.patch.object(git, "SOURCE", f"https://127.0.0.1:{silent.getsockname()[1]}/x.git"), \
                    mock.patch.object(git, "_DOWNLOAD_SECONDS", 1), self.assertRaisesRegex(UpdateError, "too long"):
                git.Git(Path(folder)).download("a" * 40, "refs/natterpad/release")


if __name__ == "__main__":
    unittest.main()
