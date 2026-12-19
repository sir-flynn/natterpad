"""The pause that `natterpad update` asks the running service for."""
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from natterpad.version import VERSION

if sys.platform == "linux":
    from natterpad.linux import quiet
    from natterpad.linux.quiet_server import serve


@unittest.skipUnless(sys.platform == "linux", "Linux only")
class QuietTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patcher = mock.patch.dict(os.environ, XDG_RUNTIME_DIR=folder.name)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.sessions = mock.Mock()

    def test_it_waits_for_the_phrase_and_lets_go_afterwards(self):
        phrase = threading.Event()
        self.sessions.pause.side_effect = phrase.is_set
        serve(self.sessions)
        self.assertEqual(quiet.running_version(), VERSION)
        self.sessions.pause.assert_not_called()
        threading.Timer(0.5, phrase.set).start()
        with quiet.quiet():
            self.assertTrue(phrase.is_set())
            self.sessions.resume.assert_not_called()
        self.wait_for_resume()

    def test_a_command_that_is_killed_does_not_leave_dictation_paused(self):
        self.sessions.pause.return_value = False
        serve(self.sessions)
        connection = socket.socket(socket.AF_UNIX)
        connection.connect(os.environ["XDG_RUNTIME_DIR"] + "/natterpad.sock")
        connection.recv(100)
        connection.sendall(b"pause\n")
        connection.close()
        self.wait_for_resume()

    def test_no_service_is_no_wait(self):
        self.assertIsNone(quiet.running_version())
        with quiet.quiet():
            pass

    def wait_for_resume(self):
        deadline = time.monotonic() + 5
        while not self.sessions.resume.called and time.monotonic() < deadline:
            time.sleep(0.01)
        self.sessions.resume.assert_called_once()


if __name__ == "__main__":
    unittest.main()
