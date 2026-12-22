import base64
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from natterpad.battery import Battery
from natterpad.desktop.artwork import small_toad
from natterpad.desktop.look import Look
from natterpad.palette import MOSS
from natterpad.updates.errors import UpdateError
from natterpad.version import Version

if sys.platform != "linux":
    raise unittest.SkipTest("Linux only")

from natterpad.linux import programs, service, tray_actions
from natterpad.linux.app import record
from natterpad.linux.picture import SIZES, pixmaps
from natterpad.linux.tray import HelperTray
from natterpad.linux.tray_state import Item, State

_READY = State(loading="", ready="Ready on the GPU", keypad=True)
_FAKE = """
import sys
print("ready", flush=True)
for line in sys.stdin:
    with open(sys.argv[1], "a") as file:
        file.write(line)
    if line == "{}\\n":
        break
    for answer in sys.argv[2:]:
        print(answer, flush=True)
"""


def labels(state):
    return [row.label for row in state.menu() if row.visible]


class StateTest(unittest.TestCase):
    def test_the_toad_shows_what_matters_most(self):
        for state, look, text in (
                (State(), Look.BUSY, "Loading the speech model"),
                (State(loading=""), Look.BUSY, "Waiting for the keypad"),
                (_READY, Look.READY, "Ready on the GPU"),
                (_READY._replace(listening=True, loading="Loading"), Look.LISTENING, "Listening"),
                (_READY._replace(listening=True, problem="No room"), Look.PROBLEM, "No room")):
            with self.subTest(look=look, text=text):
                self.assertEqual(state.status(), (look, text))
                self.assertEqual(labels(state)[0], text)

    def test_the_menu_offers_what_is_possible(self):
        self.assertEqual(labels(_READY), ["Ready on the GPU", "Check for updates", "", "Stats", "Settings",
                                          "Edit names", "Open log", "Restart", "Quit"])
        state = _READY._replace(battery=Battery(60, True), update=Version(1, 2, 3), is_service=False)
        self.assertEqual(labels(state), ["Ready on the GPU", "Keypad battery: 60%, charging", "Update to 1.2.3",
                                         "What's new in 1.2.3", "", "Stats", "Settings", "Edit names", "Quit"])
        self.assertIsNone(state._replace(checking=True).menu()[2].item)

    def test_the_rows_keep_their_places(self):
        rows = [row.item for row in _READY.menu()]
        state = _READY._replace(battery=Battery(1, False), update=Version(1, 2, 3), is_service=False, problem="No")
        self.assertEqual([row.item for row in state.menu()], rows)


class PictureTest(unittest.TestCase):
    def pixel(self, look, size, x, y):
        at = 4 * (y * size + x)
        return tuple(pixmaps(small_toad(look))[size][at:at + 4])

    def test_the_toad_is_drawn(self):
        self.assertEqual({size: len(pixels) for size, pixels in pixmaps(small_toad(Look.READY)).items()},
                         {size: 4 * size * size for size in SIZES})
        self.assertEqual(self.pixel(Look.READY, 48, 0, 0), (0, 0, 0, 0))
        self.assertEqual(self.pixel(Look.READY, 48, 24, 37), (255, *bytes.fromhex(MOSS[1:])),
                         "alpha, then its green skin")
        self.assertEqual(self.pixel(Look.PROBLEM, 48, 34, 31), (255, 255, 255, 255), "the exclamation mark")
        self.assertEqual(self.pixel(Look.PROBLEM, 48, 20, 34)[0], 0, "a gap is cut out around the sign")

    def test_each_look_is_its_own(self):
        self.assertEqual(len({pixmaps(small_toad(look))[16] for look in Look}), len(Look))


class HelperTrayTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name, "seen")
        environment = mock.patch.dict(os.environ, XDG_CONFIG_HOME=folder.name)
        environment.start()
        self.addCleanup(environment.stop)
        os.environ.pop("NATTERPAD_TRAY", None)

    def tray(self, *answers):
        tray = HelperTray(_READY, mock.Mock(), (sys.executable, "-c", _FAKE, str(self.path), *answers))
        self.addCleanup(lambda: tray._proc and (tray._proc.kill(), tray._proc.wait()))
        return tray

    def seen(self, count):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            lines = self.path.read_text().splitlines() if self.path.exists() else []
            if len(lines) >= count:
                break
            time.sleep(0.02)
        return [json.loads(line) for line in lines]

    def test_it_shows_each_change_once(self):
        tray = self.tray()
        tray.change(listening=False)
        tray.change(listening=True)
        ready, listening = self.seen(2)
        self.assertEqual((ready["status"], listening["status"]), ("Ready on the GPU", "Listening"))
        self.assertNotEqual(ready["pictures"], listening["pictures"])
        size, pixels = ready["pictures"][0]
        self.assertEqual(len(base64.b64decode(pixels)), 4 * size * size)
        self.assertEqual(ready["menu"][5], ["Stats", "stats", True])

    def test_a_choice_is_acted_on(self):
        chosen = threading.Event()
        with mock.patch("natterpad.linux.tray.act", side_effect=lambda *_: chosen.set()) as act, \
                self.assertLogs("natterpad.linux.tray", "WARNING"):
            self.tray('{"item": "no such thing", "token": ""}', '{"item": "stats", "token": "abc"}')
            self.assertTrue(chosen.wait(5))
        self.assertEqual(act.call_args.args[:3], (Item.STATS, "abc", _READY))

    def test_the_setting_turns_it_off_and_on(self):
        tray = self.tray()
        self.seen(1)
        with mock.patch.dict(os.environ, NATTERPAD_TRAY="off"):
            tray.follow_setting()
            self.assertEqual(self.seen(2)[1], {})
            self.assertEqual(tray._proc.wait(5), 0)
            tray.change(listening=True)
        tray.follow_setting()
        self.assertEqual(self.seen(3)[2]["status"], "Listening", "it kept up meanwhile")

    def test_no_helper_starts_while_it_is_off(self):
        with mock.patch.dict(os.environ, NATTERPAD_TRAY="off"):
            tray = self.tray()
            tray.change(listening=True)
            time.sleep(0.2)
            self.assertIsNone(tray._proc)

    def test_the_microphone_shows(self):
        for recording, news in ((mock.Mock(), dict(listening=True, problem="")),
                                (None, dict(problem="AU05 microphone not available"))):
            tray = mock.Mock()
            with mock.patch("natterpad.linux.app.start_recording", return_value=recording):
                self.assertIs(record(tray), recording)
            tray.change.assert_called_once_with(**news)


class ActionTest(unittest.TestCase):
    def act(self, item, state=_READY):
        self.change, self.say = mock.Mock(), mock.Mock()
        tray_actions.act(item, "abc", state, self.change, self.say)

    def run_item(self, item, state=_READY):
        """The command that is run for it, after the options of systemd-run."""
        with mock.patch.object(programs.subprocess, "run", return_value=mock.Mock(returncode=0)) as run, \
                mock.patch.object(programs.shutil, "which", side_effect=lambda name: name == "gnome-terminal"), \
                mock.patch.object(tray_actions, "create_names_file", return_value=Path("/names.txt")):
            self.act(item, state)
        command = run.call_args.args[0]
        self.assertEqual(command[:2], ["systemd-run", "--user"], "outside our own service")
        self.assertIn("--setenv=XDG_ACTIVATION_TOKEN=abc", command)
        return command[command.index("--") + 1:]

    def test_programs_are_opened(self):
        update = _READY._replace(update=Version(1, 2, 3))
        self.assertEqual(self.run_item(Item.NAMES), ["xdg-open", "/names.txt"])
        self.assertRegex(self.run_item(Item.NEWS, update)[1], r"^https://github\.com/.*/v1\.2\.3$")
        self.assertEqual(self.run_item(Item.LOG)[:3], ["gnome-terminal", "--", "journalctl"])
        for item, name in ((Item.STATS, "stats"), (Item.SETTINGS, "settings"), (Item.UPDATE, "update")):
            command = self.run_item(item, update)
            self.assertEqual((command[0], command[-1]), ("gnome-terminal", name))
            self.assertTrue(command[-2].endswith("/run.sh"))

    def test_systemd_leaves_variables_to_the_shell(self):
        script = self.run_item(Item.SETTINGS)[4]
        self.assertEqual(script, '"$$@"; exec "$${SHELL:-sh}"')

    def test_the_service_is_restarted_and_stopped(self):
        with mock.patch.object(service, "_systemctl") as systemctl:
            self.act(Item.RESTART)
            systemctl.assert_called_with("restart", "natterpad")
            self.act(Item.QUIT)
            systemctl.assert_called_with("stop", "natterpad")

    def test_a_copy_started_by_hand_just_ends(self):
        with mock.patch.object(service, "_systemctl") as systemctl, mock.patch.object(os, "kill") as kill:
            self.act(Item.QUIT, _READY._replace(is_service=False))
        kill.assert_called_once()
        systemctl.assert_not_called()

    def test_a_check_only_offers_the_update(self):
        with mock.patch.object(tray_actions, "find_newer", return_value=mock.Mock(version=Version(1, 2, 3))), \
                mock.patch.object(programs.subprocess, "run") as run:
            self.act(Item.UPDATE)
        run.assert_not_called()
        self.assertEqual(self.change.mock_calls, [mock.call(checking=True), mock.call(checking=False),
                                                  mock.call(update=Version(1, 2, 3))])
        self.assertIn("1.2.3 is available", self.say.call_args.args[0])

    def test_problems_are_told(self):
        with self.assertLogs("natterpad.linux.tray_actions", "WARNING"):
            with mock.patch.object(tray_actions, "find_newer", side_effect=UpdateError("no answer")):
                self.act(Item.UPDATE)
            self.say.assert_called_once_with("no answer")
            self.assertEqual(self.change.call_args, mock.call(checking=False))
            with mock.patch.object(programs.shutil, "which", return_value=None):
                self.act(Item.STATS)
            self.say.assert_called_once_with("no terminal app was found")


if __name__ == "__main__":
    unittest.main()
