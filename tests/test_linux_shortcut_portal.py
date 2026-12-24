"""The real helper for the keyboard key on a bus of its own, with a pretend desktop. It never meets the user's.

Needs dbus-daemon, and D-Bus for the system Python.
"""
import json
import select
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

_PYTHON = "/usr/bin/python3"
_DESKTOP = Path(__file__).with_name("fake_portal.py")
_HELPER = Path(__file__).parents[1] / "natterpad/linux/shortcut_portal.py"
_APP = "io.github.natterpad.test"
# Unlike the usual bus, it can't start programs, such as this computer's own portal.
_BUS = """<busconfig><type>session</type><listen>unix:tmpdir=/tmp</listen><policy context="default">
<allow send_destination="*" eavesdrop="true"/><allow eavesdrop="true"/><allow own="*"/></policy></busconfig>"""

if sys.platform != "linux" or not shutil.which("dbus-daemon"):
    raise unittest.SkipTest("needs Linux and dbus-daemon")
if subprocess.run([_PYTHON, "-Ic", "from gi.repository import Gio"], stderr=subprocess.DEVNULL).returncode:
    raise unittest.SkipTest("needs D-Bus for the system Python")


class ShortcutPortalTest(unittest.TestCase):
    def setUp(self):
        rules = tempfile.NamedTemporaryFile("w", suffix=".conf")
        self.addCleanup(rules.close)
        rules.write(_BUS)
        rules.flush()
        daemon = subprocess.Popen(["dbus-daemon", f"--config-file={rules.name}", "--nofork", "--print-address"],
                                  text=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.addCleanup(daemon.communicate)
        self.addCleanup(daemon.terminate)
        address = daemon.stdout.readline().strip()
        self.environment = {"PATH": "/usr/bin:/bin", "DBUS_SESSION_BUS_ADDRESS": address,
                            "DBUS_SYSTEM_BUS_ADDRESS": address}
        self.asked = []  # before the key
        self.desktop = self.start(_DESKTOP)
        self.assertEqual(self.next_line(self.desktop), {"ready": True})
        self.helper = self.start(_HELPER, _APP)
        self.assertEqual(self.helper.stdout.readline(), b"ready\n")

    def start(self, script, *arguments):
        """Unbuffered, so that select sees every line that is still to be read."""
        process = subprocess.Popen([_PYTHON, "-I", str(script), *arguments], bufsize=0, stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=self.environment)
        self.addCleanup(process.wait, 10)
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.stdin.close)  # so it ends
        return process

    def next_line(self, process, seconds=8):
        self.assertTrue(select.select([process.stdout], [], [], seconds)[0], "nothing came")
        return json.loads(process.stdout.readline())

    def send(self, process, message):
        process.stdin.write(json.dumps(message).encode() + b"\n")

    def tell(self, *command):
        """The desktop does this. Returns what it was asked meanwhile."""
        self.send(self.desktop, command)
        asked = []
        while "done" not in (news := self.next_line(self.desktop)):
            asked.append(news)
        return asked

    def hear(self, *events):
        for event in events:
            self.assertEqual(self.next_line(self.helper), event)

    def quiet(self):
        """Nothing more was said, though the helper has read all that was sent."""
        self.assertFalse(select.select([self.helper.stdout], [], [], 0.4)[0])

    def ask(self, key="F9", ask=True):
        """Returns what the desktop is asked for."""
        self.send(self.helper, {"key": key, "ask": ask})
        while "bind" not in (news := self.next_line(self.desktop)):
            self.asked.append(news)
        return news["bind"]

    def use(self, trigger="Press F9"):
        self.tell("start")
        self.ask()
        self.tell("agree", "talk-F9", trigger)
        self.hear({"event": "key", "key": "F9", "name": trigger.removeprefix("Press ")})

    def test_it_asks_for_one_key_and_tells_which_one_it_got(self):
        self.tell("start")
        self.assertEqual(self.ask(), [["talk-F9", {"description": "Hold to dictate", "preferred_trigger": "F9"}]])
        self.assertEqual(self.asked, [{"Register": _APP}])
        self.tell("agree", "talk-F9", "Press Ctrl+J")
        self.hear({"event": "key", "key": "F9", "name": "Ctrl+J"})
        self.tell("change", "talk-F9", "Press F7")
        self.hear({"event": "key", "key": "F9", "name": "F7"})
        self.tell("change", "talk-F9", "")
        self.hear({"event": "closed", "key": "F9", "why": "refused"})

    def test_a_held_key_is_one_press(self):
        self.use()
        for _ in range(2):
            for _ in range(3):  # the desktop repeats it
                self.tell("key", "talk-F9", True)
            self.hear({"event": "press"})
            self.quiet()
            self.tell("key", "talk-F9", False)
            self.hear({"event": "release"})

    def test_a_press_after_a_missed_release_is_a_new_one(self):
        self.use()
        self.tell("key", "talk-F9", True)
        self.hear({"event": "press"})
        time.sleep(2.1)
        self.tell("key", "talk-F9", True)
        self.hear({"event": "release"}, {"event": "press"})

    def test_only_the_desktop_and_our_own_key_count(self):
        self.use()
        self.tell("key", "talk-F9", True, "", True)
        self.tell("key", "talk-F8", True)
        self.tell("key", "talk-F9", True, "/org/freedesktop/portal/desktop/session/1_2/other")
        self.quiet()
        self.tell("key", "talk-F9", True)
        self.hear({"event": "press"})
        self.tell("key", "talk-F9", False, "", True)
        self.quiet()

    def test_whatever_ends_it_lets_go_of_the_key(self):
        for command in (("end_session",), ("stop",)):
            with self.subTest(command):
                self.use()
                self.tell("key", "talk-F9", True)
                self.hear({"event": "press"})
                self.tell(*command)
                self.hear({"event": "release"}, {"event": "closed", "key": "F9", "why": "lost"})
        self.use()
        self.tell("key", "talk-F9", True)
        self.hear({"event": "press"})
        self.send(self.helper, {})
        self.hear({"event": "release"})
        self.assertIn({"Close": "Session"}, [self.next_line(self.desktop), *self.tell("key", "talk-F9", True)])
        self.quiet()

    def test_nobody_is_recorded_at_a_locked_screen(self):
        self.use()
        for away, back in ((("screen", "LockedHint", True), ("screen", "LockedHint", False)),
                           (("screen", "Active", False), ("screen", "Active", True)),
                           (("sleep", True), ("sleep", False))):
            with self.subTest(away):
                self.tell("key", "talk-F9", True)
                self.hear({"event": "press"})
                self.tell(*away)
                self.hear({"event": "release"})
                self.tell("key", "talk-F9", False)
                self.tell("key", "talk-F9", True)
                self.quiet()
                self.tell(*back)
                self.tell("key", "talk-F9", True)  # still held, so this is no press
                self.quiet()
                self.tell("key", "talk-F9", False)
                self.quiet()

    def test_without_a_portal(self):
        self.send(self.helper, {"key": "F9", "ask": True})
        self.hear({"event": "closed", "key": "F9", "why": "missing"})

    def test_a_no_is_a_no(self):
        self.tell("start")
        self.ask()
        self.tell("refuse")
        self.hear({"event": "closed", "key": "F9", "why": "refused"})

    def test_the_desktop_never_asks_by_itself(self):
        """At login. A key that was agreed to before is there at once, so a desktop that says nothing is asking."""
        self.tell("start")
        self.ask(ask=False)
        self.hear({"event": "closed", "key": "F9", "why": "slow"})
        self.assertIn({"Close": "Request"}, [self.next_line(self.desktop) for _ in range(2)])
        self.ask(ask=False)
        self.tell("agree", "talk-F9", "Press F9")
        self.hear({"event": "key", "key": "F9", "name": "F9"})
        self.ask(ask=False)
        self.tell("refuse")
        self.hear({"event": "closed", "key": "F9", "why": "unasked"})
        self.assertEqual(len([news for news in self.asked if "Register" in news]), 1, "once per portal")

    def test_a_desktop_that_never_replies(self):
        self.tell("start")
        self.tell("fall_silent")
        self.ask()
        self.hear({"event": "closed", "key": "F9", "why": "slow"})
        self.assertIn({"Close": "Request"}, [self.next_line(self.desktop) for _ in range(2)])

    def test_a_desktop_that_does_not_know_the_app(self):
        self.tell("start")
        self.tell("forget_app")
        self.send(self.helper, {"key": "F9", "ask": True})
        self.hear({"event": "unregistered", "error": "org.freedesktop.portal.Error.Failed"},
                  {"event": "closed", "key": "F9", "why": "unknown"})

    def test_the_names_of_keys_are_those_of_the_desktop(self):
        self.tell("start")
        self.assertEqual(self.ask("ScrollLock")[0][1]["preferred_trigger"], "Scroll_Lock")

    def test_it_never_opens_an_input_device(self):
        self.use()
        opened = [str(link.readlink()) for link in Path(f"/proc/{self.helper.pid}/fd").iterdir()]
        self.assertFalse([path for path in opened if path.startswith("/dev/") and path != "/dev/null"])

    def test_it_ends_with_natterpad(self):
        self.use()
        self.helper.stdin.close()
        self.assertEqual(self.helper.wait(5), 0)


if __name__ == "__main__":
    unittest.main()
