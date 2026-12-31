"""The real helper that asks which window is focused, while the desktop's accessibility service comes and goes.

The service is a second one, with a bus and a runtime folder of its own, so the user's is never touched.
"""
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

if sys.platform != "linux":
    raise unittest.SkipTest("Linux only")

from natterpad.linux import focus
from natterpad.linux.accessibility import switched_off
from tests.private_bus import start_bus

_SERVICE = Path("/usr/libexec/at-spi-bus-launcher")
_SECONDS = 10

_ATSPI = "import gi; gi.require_version('Atspi', '2.0')"

if not _SERVICE.exists() or subprocess.run([focus._SYSTEM_PYTHON, "-Ic", _ATSPI], stderr=subprocess.DEVNULL).returncode:
    raise unittest.SkipTest("needs the accessibility service, and Atspi for the system Python")

_UNKNOWN, _NONE = None, ""  # nobody can tell, and no window is focused


class AccessibilityTest(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        environment = mock.patch.dict(os.environ, {
            "PATH": "/usr/bin:/bin", "HOME": home.name, "XDG_RUNTIME_DIR": home.name, "GSETTINGS_BACKEND": "memory",
            "DBUS_SESSION_BUS_ADDRESS": start_bus(self)}, clear=True)
        environment.start()
        self.addCleanup(environment.stop)
        self.socket = Path(home.name, "at-spi/bus")
        self.helper = focus._Helper()
        self.addCleanup(self.helper._stop)
        quiet = mock.patch.object(focus.log, "warning")
        quiet.start()
        self.addCleanup(quiet.stop)

    def start(self):
        service = subprocess.Popen([_SERVICE, "--launch-immediately"], stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL)
        self.addCleanup(self.end, service)
        deadline = time.monotonic() + _SECONDS
        while not self.socket.exists():
            self.assertLess(time.monotonic(), deadline, "the service didn't start")
            time.sleep(0.02)
        return service

    def end(self, service):
        if service.poll() is None:
            subprocess.run(["pkill", "-P", str(service.pid)])  # its bus
            service.kill()
            service.wait(_SECONDS)
        self.socket.unlink(missing_ok=True)

    def window(self):
        time.sleep(2 * focus._SAME_MOMENT)
        return self.helper.ask()[1]

    def test_it_is_noticed_at_once(self):
        self.assertEqual([self.window(), self.window()], [_UNKNOWN] * 2)
        service = self.start()
        self.assertEqual([self.window(), self.window()], [_NONE] * 2)
        self.end(service)
        self.assertEqual([self.window(), self.window()], [_UNKNOWN] * 2)
        self.start()
        self.assertEqual(self.window(), _NONE)

    def test_the_helper_stays_while_there_is_no_service(self):
        ended = subprocess.run([focus._SYSTEM_PYTHON, "-I", str(focus._LOOKUP)], input="\ntitle\n",
                               capture_output=True, text=True, timeout=_SECONDS)
        self.assertEqual((ended.returncode, ended.stdout), (0, '[null, null, null, ""]\n' * 2))

    def test_the_switch(self):
        self.assertFalse(switched_off(), "nobody can tell without the service")
        self.start()
        self.assertTrue(switched_off())
        subprocess.run(["busctl", "--user", "set-property", "org.a11y.Bus", "/org/a11y/bus", "org.a11y.Status",
                        "IsEnabled", "b", "true"], check=True, timeout=_SECONDS)
        self.assertFalse(switched_off())

    def test_a_restart_that_nobody_noticed(self):
        self.end((self.start(), self.window())[0])
        self.start()
        first = self.helper._proc
        self.assertEqual(self.window(), _UNKNOWN, "it was still connected to the old one")
        self.assertEqual(self.window(), _NONE)
        self.assertIsNot(self.helper._proc, first)


if __name__ == "__main__":
    unittest.main()
