"""`natterpad update` from start to end. What happens when it fails is in test_linux_rollback.py."""
import os
import secrets
import signal
import subprocess
import sys
import threading
import time
import unittest

from natterpad.version import VERSION
from tests.fake_github import content
from tests.linux_update_case import FORGET, RESTART, SUDO, SYNC, LinuxUpdateCase, git
from tests.update_case import LATEST, NEWER, describe, signed


@unittest.skipUnless(sys.platform == "linux", "Linux only")
class LinuxUpdateTest(LinuxUpdateCase):
    def test_main_moves_to_the_release_and_keeps_everything(self):
        self.start_service()
        self.calls()
        (self.app / "notes.txt").write_text("mine")
        new = self.release()
        self.assertIn(f"Natterpad is now {NEWER}", self.succeed())
        self.assertEqual(self.head(), new)
        self.assertEqual(git(self.app, "branch", "--show-current"), "main")
        self.assertEqual(self.running(), NEWER)
        self.assertEqual(self.calls(), [SYNC, *RESTART], "install.sh isn't needed")
        self.assertEqual(self.settings.read_text(), '{"talk-key": "F15"}')
        self.assertEqual((self.app / "notes.txt").read_text(), "mine")
        self.assertEqual(git(self.app, "for-each-ref", "refs/natterpad/previous"), "")
        self.assertIn("is the newest version", self.succeed())

    def test_a_release_moves_to_the_next_one(self):
        git(self.app, "checkout", "--quiet", "--detach", f"v{VERSION}")
        for version in (NEWER, "9.0.2"):
            new = self.release(version)
            self.succeed()
            self.assertEqual(self.head(), new)
            path = self.origin / "natterpad/version.py"
            path.write_text(path.read_text().replace(f'"{version}"', f'"{VERSION}"'))

    def test_a_folder_with_work_in_it_is_left_alone(self):
        self.release()
        (self.app / "run.sh").write_text((self.app / "run.sh").read_text() + "# mine\n")
        self.refuse("changes of its own")
        git(self.app, "checkout", "--quiet", "run.sh")
        git(self.app, "switch", "--quiet", "--create", "mine")
        self.refuse("isn't on main")
        git(self.app, "switch", "--quiet", "main")
        git(self.app, "commit", "--quiet", "--allow-empty", "--message", "mine")
        self.refuse("commits that the release doesn't", self.head())
        git(self.app, "checkout", "--quiet", "--detach")
        self.refuse("isn't on main or on a release", self.head())
        self.assertEqual(self.calls(), [])

    def test_a_file_of_the_users_is_never_overwritten(self):
        self.release(extra="theirs")
        (self.app / "extra").write_text("mine")
        self.refuse("move yours elsewhere: extra")
        self.assertEqual((self.app / "extra").read_text(), "mine")
        self.assertEqual(self.calls(), [])

    def test_being_offline_changes_nothing(self):
        self.github.close()
        self.refuse("GitHub could not be reached")

    def test_only_the_signed_commit_counts(self):
        new = self.release()
        git(self.origin, "commit", "--quiet", "--allow-empty", "--message", "later")
        git(self.origin, "tag", "--force", "--annotate", f"v{NEWER}", "--message", "moved")
        self.serve_git()
        self.succeed()
        self.assertEqual(self.head(), new)

    def test_unsigned_releases_are_refused(self):
        self.release()
        self.publish(signed(describe(commit=self.old))[:-1])
        self.refuse("isn't signed")
        self.assertEqual(self.calls(), [])

    def test_dictation_goes_on_during_the_download(self):
        self.start_service()
        self.release()
        pack = next(path for path in self.github.answers if path.endswith(".pack"))
        send, asked, go_on = self.github.answers[pack], threading.Event(), threading.Event()

        def slowly(request):
            asked.set()
            go_on.wait(20)
            send(request)
        self.github.answers[pack] = slowly
        command = subprocess.Popen([self.app / "run.sh", "update"], env=self.environment, text=True,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.assertTrue(asked.wait(20))
        self.assertFalse((self.home / "paused").exists())
        go_on.set()
        output, _ = command.communicate(timeout=30)
        self.assertEqual(command.returncode, 0, output)
        self.assertTrue((self.home / "paused").exists(), "the service was asked to pause afterwards")

    def test_a_download_has_a_largest_size(self):
        self.release(large=secrets.token_hex(50_000))
        path = self.app / "natterpad/linux/git.py"
        path.write_text(path.read_text().replace("200_000_000", "20_000"))
        git(self.app, "commit", "--quiet", "--all", "--message", "a lower limit")
        git(self.app, "tag", "--force", f"v{VERSION}")
        git(self.app, "checkout", "--quiet", "--detach")
        self.refuse("could not be downloaded", self.head())

    def test_a_download_that_stalls_is_given_up(self):
        self.release()
        path = self.app / "natterpad/linux/git.py"
        path.write_text(path.read_text().replace("lowSpeedTime=30", "lowSpeedTime=2"))
        git(self.app, "commit", "--quiet", "--all", "--message", "less patience")
        git(self.app, "tag", "--force", f"v{VERSION}")
        git(self.app, "checkout", "--quiet", "--detach")
        pack = next(path for path in self.github.answers if path.endswith(".pack"))

        def stall(request):
            content(b"PACK", length=1_000_000)(request)
            time.sleep(20)
        self.github.answers[pack] = stall
        before = time.monotonic()
        self.refuse("could not be downloaded", self.head())
        self.assertLess(time.monotonic() - before, 15)
        self.assertEqual(self.calls(), [])

    def test_ctrl_c_during_the_download_is_one_line(self):
        self.release()
        asked = threading.Event()

        def never(_request):
            asked.set()
            time.sleep(20)
        self.github.answers[LATEST] = never
        command = subprocess.Popen([self.app / "run.sh", "update"], env=self.environment, text=True,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
        self.assertTrue(asked.wait(20))
        os.killpg(command.pid, signal.SIGINT)
        output, _ = command.communicate(timeout=10)
        self.assertEqual(output, "natterpad: Stopped. Nothing was changed.\n")

    def test_install_steps_run_again_when_they_change(self):
        self.start_service()
        self.calls()
        self.release(**{"deploy/70-natterpad.rules": "# new\n"})
        self.succeed()
        calls = self.calls()
        self.assertEqual(calls[:2], [SUDO, SYNC], "the password is asked for before anything changes")
        self.assertTrue(any(call.startswith("sudo install") for call in calls), calls)
        self.assertNotIn("systemctl --user enable --now natterpad.service", calls)
        self.assertEqual(calls[-3:], [FORGET, *RESTART], "the approval ends before the wait for the new version")

    def test_an_approval_that_the_user_had_is_left_alone(self):
        (self.home / "approved").touch()
        self.release(**{"deploy/70-natterpad.rules": "# new\n"})
        self.succeed()
        self.assertNotIn(FORGET, self.calls())

    def test_a_refused_password_changes_nothing(self):
        (self.home / "refused").touch()
        self.release(**{"deploy/70-natterpad.rules": "# new\n"})
        self.refuse("sudo failed")
        self.assertEqual(self.calls(), [SUDO, FORGET])

    def test_a_stopped_service_stays_stopped(self):
        (self.home / "state").write_text("inactive\n")
        self.release(**{"deploy/70-natterpad.rules": "# new\n"})
        self.succeed()
        calls = self.calls()
        self.assertFalse([call for call in calls if "restart" in call or "enable" in call], calls)

    def test_a_systemd_that_does_not_answer_changes_nothing(self):
        (self.home / "unreachable").touch()
        self.release()
        self.refuse("doesn't say how the natterpad service is")
        self.assertEqual(self.calls(), [])


if __name__ == "__main__":
    unittest.main()
