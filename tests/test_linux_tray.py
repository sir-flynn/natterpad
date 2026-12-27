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
from natterpad.desktop.look import Look
from natterpad.talk_keys import TalkKeys
from natterpad.updates.errors import UpdateError
from natterpad.version import Version

if sys.platform != "linux":
    raise unittest.SkipTest("Linux only")

from natterpad.linux import programs, service, tray_actions
from natterpad.linux.app import record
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
                (State(loading="", ready="Ready on the GPU", keyboard_key="F9"), Look.READY,
                 "Ready on the GPU. Hold F9 to talk"),
                (_READY, Look.READY, "Ready on the GPU"),
                (_READY._replace(listening=True, microphone="Yeti"), Look.LISTENING, "Listening: Yeti"),
                (_READY._replace(listening=True, loading="Loading"), Look.LISTENING, "Listening"),
                (_READY._replace(listening=True, problem="No room"), Look.PROBLEM, "No room")):
            with self.subTest(look=look, text=text):
                self.assertEqual(state.status(), (look, text))
                self.assertEqual(labels(state)[0], text)

    def test_the_menu_offers_what_is_possible(self):
        self.assertEqual(labels(_READY), ["Ready on the GPU", "Check for updates", "", "Stats", "Settings",
                                          "Open log", "Restart", "Quit"])
        state = _READY._replace(battery=Battery(60, True), update=Version(1, 2, 3), is_service=False)
        self.assertEqual(labels(state), ["Ready on the GPU", "Keypad battery: 60%, charging", "Update to 1.2.3",
                                         "What's new in 1.2.3", "", "Stats", "Settings",
                                         "Quit"])
        self.assertIsNone(state._replace(checking=True).menu()[2].item)
        self.assertEqual(labels(_READY._replace(suggestions=2))[2], "Answer a question (2)…")

    def test_the_rows_keep_their_places(self):
        rows = [row.item for row in _READY.menu()]
        state = _READY._replace(battery=Battery(1, False), update=Version(1, 2, 3), is_service=False, problem="No", suggestions=1)
        self.assertEqual([row.item for row in state.menu()], rows)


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
        self.addCleanup(self.stop, tray)
        return tray

    def stop(self, tray):
        """Before its folder is deleted, also if it is only just starting."""
        self.wait_until(tray._messages.empty)
        with mock.patch.object(tray, "_launch", side_effect=OSError), tray._lock:
            if tray._proc:
                tray._proc.kill()
                tray._proc.wait()

    def seen(self, count):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            written = self.path.read_text() if self.path.exists() else ""
            lines = written.split("\n")[:-1]  # without one that is still being written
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
        pixels = base64.b64decode(pixels)
        self.assertEqual(len(pixels), 4 * size * size)
        self.assertEqual(pixels[:4], bytes(4), "clear in the corner")
        chin = 4 * (12 * size + size // 2)
        alpha, red, green, blue = pixels[chin:chin + 4]
        self.assertTrue(alpha == 255 and green > red > blue, "its green skin")
        self.assertEqual(ready["menu"][6], ["Stats", "stats", True])

    def test_a_choice_is_acted_on(self):
        chosen = threading.Event()
        with mock.patch("natterpad.linux.tray.act", side_effect=lambda *_: chosen.set()) as act, \
                self.assertLogs("natterpad.linux.tray", "WARNING"):
            self.tray('{"item": "no such thing", "token": ""}', '{"item": "stats", "token": "abc"}')
            self.assertTrue(chosen.wait(5))
        self.assertEqual(act.call_args.args[:3], (Item.STATS, "abc", _READY))

    def test_a_choice_is_not_repeated_while_it_runs(self):
        done, stats, log = threading.Event(), '{"item": "stats", "token": ""}', '{"item": "log", "token": ""}'
        self.addCleanup(done.set)
        with mock.patch("natterpad.linux.tray.act", side_effect=lambda *_: done.wait(5)) as act:
            tray = self.tray()
            for line in (stats, stats, log):
                tray._chosen(line)
            self.wait_until(lambda: act.call_count == 2)
            self.assertEqual({call.args[0] for call in act.call_args_list}, {Item.STATS, Item.LOG})
            done.set()
            self.wait_until(lambda: not tray._running)
            tray._chosen(stats)
            self.wait_until(lambda: act.call_count == 3)

    def test_an_answer_waits_for_the_end_of_a_phrase(self):
        idle, waiting = threading.Event(), threading.Event()
        self.addCleanup(idle.set)
        tray = self.tray()
        tray.speak_after(lambda: (waiting.set(), idle.wait(5)))
        with mock.patch("natterpad.linux.tray.act", side_effect=lambda *arguments: arguments[-1]("the newest")):
            tray._chosen('{"item": "update", "token": ""}')
            self.assertTrue(waiting.wait(5))
            tray._say.assert_not_called()
            idle.set()
            self.wait_until(lambda: tray._say.called)
        tray._say.assert_called_once_with("the newest")

    def wait_until(self, happened):
        deadline = time.monotonic() + 5
        while not happened():
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.01)

    def test_a_stuck_helper_is_replaced(self):
        code = "import time; print('ready', flush=True); time.sleep(60)"
        with mock.patch("natterpad.linux.helper._STUCK_SECONDS", 0.2), \
                self.assertLogs("natterpad.linux.helper", "WARNING") as logs:
            tray = HelperTray(_READY, mock.Mock(), (sys.executable, "-c", code))
            self.addCleanup(lambda: (tray._proc.kill(), tray._proc.wait()))
            self.wait_until(lambda: tray._proc)
            stuck = tray._proc
            for number in range(5):  # each about 20 KB, and a pipe holds 64 KB
                tray.change(listening=number % 2 == 0)
            self.assertNotEqual(stuck.wait(5), 0)
            self.wait_until(lambda: tray._proc is not stuck and tray._messages.empty())
        self.assertIn("TimeoutError", logs.output[0])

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
        for recording, news in ((mock.Mock(other_microphone=""), dict(listening=True, microphone="", problem="")),
                                (None, dict(problem="AU05 microphone not available"))):
            tray = mock.Mock()
            with mock.patch("natterpad.linux.app.start_recording", return_value=recording):
                self.assertIs(record(tray, TalkKeys(), mock.Mock()), recording)
            tray.change.assert_called_once_with(**news)


class ActionTest(unittest.TestCase):
    def setUp(self):
        """Nothing here may open a real program."""
        patcher = mock.patch.object(programs.subprocess, "run", side_effect=self.run_program)
        self.run_mock = patcher.start()
        self.addCleanup(patcher.stop)
        self.gtk = True

    def run_program(self, command, **_options):
        checks_gtk = command[0] == "/usr/bin/python3"
        return mock.Mock(returncode=int(checks_gtk and not self.gtk), stdout="", stderr="")

    def act(self, item, state=_READY):
        self.change, self.say = mock.Mock(), mock.Mock()
        tray_actions.act(item, "abc", state, self.change, self.say)

    def run_item(self, item, state=_READY):
        """The command that is run for it, after the options of systemd-run."""
        with mock.patch.object(programs.shutil, "which", side_effect=lambda name: name == "gnome-terminal"):
            self.act(item, state)
        command = self.run_mock.call_args.args[0]
        self.assertEqual(command[:2], ["systemd-run", "--user"], "outside our own service")
        self.assertIn("--setenv=XDG_ACTIVATION_TOKEN=abc", command)
        return command[command.index("--") + 1:]

    def test_programs_are_opened(self):
        update = _READY._replace(update=Version(1, 2, 3))
        self.assertRegex(self.run_item(Item.NEWS, update)[1], r"^https://github\.com/.*/v1\.2\.3$")
        self.assertEqual(self.run_item(Item.LOG)[:3], ["gnome-terminal", "--", "journalctl"])
        command = self.run_item(Item.UPDATE, update)
        self.assertEqual((command[0], command[-1]), ("gnome-terminal", "update"))
        self.assertTrue(command[-2].endswith("/run.sh"))

    def test_the_stats_and_the_settings_open_in_a_window(self):
        for item in (Item.STATS, Item.SETTINGS):
            command = self.run_item(item)
            self.assertTrue(command[2].endswith("/stats_window.py"), command)
            self.assertEqual((command[4], command[-1]), (item, "natterpad.linux.stats_picture"))

    def test_without_gtk_they_open_in_a_terminal(self):
        self.gtk = False
        for item in (Item.STATS, Item.SETTINGS):
            command = self.run_item(item)
            self.assertEqual((command[0], command[-1]), ("gnome-terminal", item))

    def test_the_window_knows_the_settings_of_the_service(self):
        with mock.patch.dict(programs.os.environ, {"NATTERPAD_DIAL": "letter", "NATTERPAD_OTHER": "private"}):
            self.run_item(Item.SETTINGS)
        command = self.run_mock.call_args.args[0]
        self.assertIn("--setenv=NATTERPAD_DIAL=letter", command)
        self.assertNotIn("private", " ".join(command))

    def test_systemd_leaves_variables_to_the_shell(self):
        self.gtk = False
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
        with mock.patch.object(tray_actions, "find_newer", return_value=mock.Mock(version=Version(1, 2, 3))):
            self.act(Item.UPDATE)
        self.run_mock.assert_not_called()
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
                self.act(Item.LOG)
            self.say.assert_called_once_with("no terminal app was found")


if __name__ == "__main__":
    unittest.main()
