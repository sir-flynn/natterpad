"""Installing an update from the menu on Windows and Mac, with stand-ins for the app."""
import contextlib
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from natterpad import settings
from natterpad.desktop.updates import Updates
from natterpad.updates.errors import UpdateError
from natterpad.updates.releases import find_newer
from natterpad.version import VERSION, parse
from tests.update_case import NEWER, UpdateCase, describe, signed

if sys.platform == "win32":
    from natterpad.windows.update import open_locked
else:
    from natterpad.macos import update as mac_update


class MenuTest(UpdateCase):
    """The Windows and Mac menu item, with a stand-in for what replaces the app."""

    def setUp(self):
        super().setUp()
        self.publish_installers(b"installer")
        self.patch(mock.patch.object(sys, "frozen", True, create=True))
        self.menu = mock.Mock()
        self.steps = []
        self.sessions = SimpleNamespace(wait_until_idle=lambda: None, resume=lambda: self.steps.append("resume"),
                                        pause=mock.Mock(side_effect=[False, True]))

    def install(self, replace, ready=True, offered=True):
        @contextlib.contextmanager
        def prepare(release, _between):
            self.steps.append(str(release.version))
            yield replace
        updates = Updates(self.menu, prepare, lambda: None)
        if ready:
            updates.use(self.sessions)
        if offered:
            updates._found(parse(NEWER), False)
            self.menu.reset_mock()
        updates._act()
        return updates

    def test_it_waits_for_the_phrase_and_then_replaces(self):
        self.install(lambda: self.steps.append("replace"))
        self.assertEqual(self.steps, [NEWER, "replace", "resume"])
        self.assertEqual(self.sessions.pause.call_count, 2)
        shown = [call.args for call in self.menu.show_update.call_args_list]
        self.assertEqual([args[1:] for args in shown], [("Checking for updates…",), ("Downloading 9.0.1…",),
                                                              ("Installing 9.0.1…",), ()])

    def test_checking_by_hand_offers_but_does_not_install(self):
        settings.change("updates", "off")
        updates = self.install(lambda: self.steps.append("replace"), ready=False, offered=False)
        self.assertEqual(self.steps, [])
        self.assertIn(f"{NEWER} is available", self.menu.tell.call_args.args[0])
        self.assertEqual(self.menu.show_update.call_args.args, (parse(NEWER),))
        updates._act()
        self.assertEqual(self.steps, [NEWER, "replace"])

    def test_checking_by_hand_says_when_there_is_nothing_or_no_answer(self):
        self.publish(signed(describe(VERSION)))
        self.install(None, offered=False)
        self.menu.tell.assert_called_once_with("You already have the newest version.")
        self.github.close()
        self.menu.reset_mock()
        with self.assertLogs("natterpad", "WARNING"):
            self.install(None, offered=False)
        self.menu.tell.assert_called_once_with("GitHub could not be reached.")
        self.assertEqual(self.menu.show_update.call_args.args, (None,))

    def test_a_version_where_dictation_never_starts_can_be_replaced(self):
        self.install(lambda: self.steps.append("replace"), ready=False)
        self.assertEqual(self.steps, [NEWER, "replace"])

    def test_dictation_that_becomes_ready_during_the_swap_is_paused(self):
        self.sessions.pause.side_effect = lambda: self.steps.append("pause")

        @contextlib.contextmanager
        def prepare(_release, _between):
            yield lambda: updates.use(self.sessions)
        updates = Updates(self.menu, prepare, lambda: None)
        updates._found(parse(NEWER), False)
        updates._act()
        self.assertEqual(self.steps, ["pause", "resume"])

    def test_a_failure_is_told_and_dictation_goes_on(self):
        def fail():
            raise UpdateError("The installer stopped with code 5.")
        with self.assertLogs("natterpad", "WARNING"):
            self.install(fail)
        self.assertEqual(self.steps[-1], "resume")
        self.menu.tell.assert_called_once()
        self.assertIn("code 5", self.menu.tell.call_args.args[0])
        self.assertEqual(self.menu.show_update.call_args.args, (parse(NEWER),), "it can be tried again")

    def test_paths_stay_out_of_the_log(self):
        def fail():
            raise PermissionError(13, "denied", "/home/someone/file")
        with self.assertLogs("natterpad", "ERROR") as logs:
            self.install(fail)
        self.assertNotIn("someone", "".join(logs.output))


@unittest.skipIf(sys.platform == "win32", "Mac")
class MacSwapTest(UpdateCase):
    """The swap itself, with a folder of scripts as the app."""

    def setUp(self):
        super().setUp()
        self.app = self.folder / "Applications/Natterpad.app"
        self.make_app(self.app, VERSION)
        self.calls = []
        self.patch(mock.patch.object(mac_update, "app_bundle", lambda: self.app))
        self.patch(mock.patch.object(mac_update, "start", self.calls.append))
        if sys.platform != "darwin":
            self.patch(mock.patch.object(mac_update, "_swap", self.swap))

    def swap(self, one, other):
        """What macOS does in one step."""
        aside = self.folder / "aside"
        one.rename(aside)
        other.rename(one)
        aside.rename(other)

    def make_app(self, app, version):
        program = app / "Contents/MacOS/Natterpad"
        program.parent.mkdir(parents=True)
        program.write_text(f"#!/bin/sh\necho {version}\n")
        program.chmod(0o755)

    def archive(self, version):
        with tempfile.TemporaryDirectory() as folder:
            self.make_app(Path(folder, "Natterpad.app"), version)
            with tarfile.open(self.folder / "app.tar.xz", "w:xz") as files:
                files.add(Path(folder, "Natterpad.app"), "Natterpad.app")
        return (self.folder / "app.tar.xz").read_bytes()

    def update(self):
        with mac_update.prepare(lambda: self.calls.append("quit"), find_newer(), lambda: None) as replace:
            replace()

    def installed(self):
        return subprocess.run([self.app / "Contents/MacOS/Natterpad"], capture_output=True, text=True).stdout.strip()

    def check_tidy(self, version):
        self.assertEqual(self.installed(), version)
        self.assertEqual([item.name for item in self.app.parent.iterdir()], ["Natterpad.app"])

    def test_the_app_is_replaced_and_started(self):
        self.publish_installers(self.archive(NEWER))
        self.update()
        self.assertEqual(self.calls, ["--restarted", "quit"])
        self.check_tidy(NEWER)

    def test_a_version_that_does_not_run_changes_nothing(self):
        self.publish_installers(self.archive("something else"))
        with self.assertRaisesRegex(UpdateError, "doesn't run"):
            self.update()
        self.assertEqual(self.calls, [])
        self.check_tidy(VERSION)

    def test_the_old_app_is_put_back_if_the_new_one_cannot_be_opened(self):
        self.publish_installers(self.archive(NEWER))
        with mock.patch.object(mac_update, "start", side_effect=OSError), self.assertRaises(UpdateError):
            self.update()
        self.check_tidy(VERSION)

    def test_an_archive_cannot_write_elsewhere(self):
        with tarfile.open(self.folder / "app.tar.xz", "w:xz") as files:
            files.add(__file__, "../escaped")
        self.publish_installers((self.folder / "app.tar.xz").read_bytes())
        with self.assertRaises(tarfile.FilterError):
            self.update()
        self.check_tidy(VERSION)


@unittest.skipUnless(sys.platform == "win32", "Windows")
class WindowsLockTest(unittest.TestCase):
    def test_a_checked_installer_cannot_be_swapped(self):
        with tempfile.TemporaryDirectory() as folder:
            program = Path(folder, "inner", "setup.exe")
            program.parent.mkdir()
            program.write_bytes(Path(os.environ["SystemRoot"], "System32", "whoami.exe").read_bytes())
            with open_locked(program):
                for swap in (lambda: program.open("r+b"), program.unlink, lambda: program.rename(f"{program}.old"),
                             lambda: program.parent.rename(Path(folder, "moved"))):
                    with self.assertRaises(PermissionError):
                        swap()
                self.assertEqual(subprocess.run([program], capture_output=True).returncode, 0, "it still runs")
            program.unlink()


if __name__ == "__main__":
    unittest.main()
