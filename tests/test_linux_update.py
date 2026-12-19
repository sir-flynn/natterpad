"""`natterpad update` from start to end in a temporary home, with stand-ins for GitHub, systemctl and uv.

Nothing real is touched. The service is a small program that answers as the real one does.
"""
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from natterpad.version import VERSION
from tests.fake_github import content
from tests.update_case import KEY, NEWER, UpdateCase, describe, signed

if sys.platform == "linux":
    from natterpad.linux import quiet

ROOT = Path(__file__).parents[1]
_SERVICE = """import sys, time
sys.path.insert(0, sys.argv[1])
from types import SimpleNamespace
from natterpad.linux.quiet import serve
from natterpad.sessions import Sessions
session = SimpleNamespace(busy=False)
serve(Sessions(session))
time.sleep(60)
"""
# Keeps the number of crashes in a file. A version with a file called "broken" in it never gets ready.
_SYSTEMCTL = """echo systemctl "$@" >> {home}/calls
case "$2" in
  show) case "$*" in
    *ActiveState*) cat {home}/state ;;
    *NRestarts*) [ -e {app}/broken ] && [ -s {home}/started ] && echo x >> {home}/crashes; wc -l < {home}/crashes ;;
  esac ;;
  restart) [ -s {home}/pid ] && kill $(cat {home}/pid); rm -f {home}/run/natterpad.sock
    echo yes > {home}/started
    [ -e {app}/broken ] || {{ {python} {home}/service.py {app} > /dev/null 2>&1 & echo $! > {home}/pid; }} ;;
esac
"""
_UV = """echo uv "$@" >> {home}/calls
[ ! -e {app}/unsyncable ] || exit 1
[ ! -e {app}/slow ] || exec sleep 60
"""


def git(folder, *arguments):
    identity = ("-c", "user.name=Test", "-c", "user.email=test@example.com", "-c", "commit.gpgsign=false",
                "-c", "tag.gpgsign=false")
    return subprocess.run(["git", "-C", folder, *identity, *arguments], check=True, capture_output=True,
                          text=True).stdout.strip()


@unittest.skipUnless(sys.platform == "linux", "Linux only")
class LinuxUpdateTest(UpdateCase):
    def setUp(self):
        super().setUp()
        self.home, self.origin, self.app = self.folder, self.folder / "origin", self.folder / "app"
        for name in ("run", "stubs", ".config/systemd/user", ".config/natterpad", ".local/state/natterpad"):
            (self.home / name).mkdir(parents=True)
        self.old = self.make_origin()
        git(self.home, "clone", "--quiet", self.origin, self.app)
        self.script(self.app / ".venv/bin/python", f'exec {sys.executable} "$@"')
        places = {"home": self.home, "app": self.app, "python": sys.executable}
        self.script(self.home / "stubs/systemctl", _SYSTEMCTL.format(**places))
        self.script(self.home / "stubs/uv", _UV.format(**places))
        self.script(self.home / "stubs/sudo", f'echo sudo "$@" >> {self.home}/calls')
        (self.home / "service.py").write_text(_SERVICE)
        (self.home / "state").write_text("active\n")
        (self.home / "calls").touch()
        (self.home / "crashes").touch()
        (self.home / ".config/systemd/user/natterpad.service").write_text(
            f"[Service]\nExecStart={self.app}/run.sh\n")
        self.settings = self.home / ".config/natterpad/settings.json"
        self.settings.write_text('{"talk-key": "F15"}')
        self.environment = {
            "HOME": str(self.home), "XDG_RUNTIME_DIR": str(self.home / "run"),
            "PATH": f"{self.home}/stubs:/usr/bin:/bin",
            "SSL_CERT_FILE": str(self.certificate), "GIT_SSL_CAINFO": str(self.certificate)}
        self.addCleanup(self.stop_service)

    def make_origin(self):
        """The files of this folder as they are now, except that updates come from the stand-in."""
        listed = subprocess.run(["git", "-C", ROOT, "ls-files", "-co", "--exclude-standard", "natterpad", "deploy",
                                 "gnome", "*.sh", "pyproject.toml", ".gitignore"],
                                check=True, capture_output=True, text=True)
        for name in listed.stdout.split():
            if (ROOT / name).is_file():
                (self.origin / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(ROOT / name, self.origin / name)
        (self.origin / "natterpad/updates/trust.py").write_text(
            f'REPOSITORY = "{self.github.repository}"\nHOSTS = {{"{self.github.host}"}}\n'
            f'PUBLIC_KEYS = ("{KEY.verify_key.encode().hex()}",)\n')
        git(self.origin, "init", "--quiet", "--initial-branch=main")
        return self.commit(VERSION)

    def commit(self, version, **files):
        path = self.origin / "natterpad/version.py"
        path.write_text(path.read_text().replace(f'"{VERSION}"', f'"{version}"'))
        for name, text in files.items():
            (self.origin / name).write_text(text)
        git(self.origin, "add", "--all")
        git(self.origin, "commit", "--quiet", "--allow-empty", "--message", version)
        git(self.origin, "tag", "--annotate", f"v{version}", "--message", version)
        return git(self.origin, "rev-parse", "HEAD")

    def release(self, version=NEWER, **files):
        commit = self.commit(version, **files)
        self.serve_git()
        self.publish(signed(describe(version, commit=commit)))
        return commit

    def serve_git(self):
        """git can read a plain folder of files over HTTPS."""
        git(self.origin, "repack", "-adq")
        git(self.origin, "update-server-info")
        folder = self.origin / ".git"
        for path in folder.rglob("*"):
            if path.is_file():
                name = path.relative_to(folder)
                data = content(path.read_bytes())
                self.github.answers[f".git/{name}"] = data
                self.github.answers[f".git/{name}?service=git-upload-pack"] = data

    def script(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"#!/bin/bash\n{text}\n")
        path.chmod(0o755)

    def start_service(self):
        subprocess.run([self.home / "stubs/systemctl", "--user", "restart"], env=self.environment, check=True)
        self.assertEqual(self.running(), VERSION)

    def stop_service(self):
        pid = self.home / "pid"
        if pid.exists() and pid.read_text().strip():
            try:
                os.kill(int(pid.read_text()), signal.SIGTERM)
            except ProcessLookupError:
                pass

    def update(self):
        return subprocess.run([self.app / "run.sh", "update"], env=self.environment, capture_output=True, text=True,
                              timeout=60)

    def succeed(self):
        result = self.update()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def refuse(self, words, commit=None):
        result = self.update()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(words, " ".join(result.stderr.split()), result.stdout)
        self.assertEqual(self.head(), commit or self.old)
        return result.stdout

    def head(self):
        return git(self.app, "rev-parse", "HEAD")

    def calls(self):
        calls = [line for line in (self.home / "calls").read_text().splitlines() if " show " not in line]
        (self.home / "calls").write_text("")
        return calls

    def running(self):
        with mock.patch.dict(os.environ, XDG_RUNTIME_DIR=str(self.home / "run")):
            deadline = time.monotonic() + 10
            while not (version := quiet.running_version()) and time.monotonic() < deadline:
                time.sleep(0.05)
            return version

    def test_main_moves_to_the_release_and_keeps_everything(self):
        self.start_service()
        self.calls()
        (self.app / "notes.txt").write_text("mine")
        new = self.release()
        self.assertIn(f"Natterpad is now {NEWER}", self.succeed())
        self.assertEqual(self.head(), new)
        self.assertEqual(git(self.app, "branch", "--show-current"), "main")
        self.assertEqual(self.running(), NEWER)
        self.assertEqual(self.calls(), ["uv sync --locked", "systemctl --user daemon-reload",
                                        "systemctl --user restart natterpad"], "install.sh isn't needed")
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
        self.refuse("you still have Natterpad")
        self.assertEqual((self.app / "extra").read_text(), "mine")

    def test_a_tag_that_is_not_the_signed_commit_is_refused(self):
        self.release()
        self.publish(signed(describe(commit=self.old)))
        self.refuse("isn't the commit that was signed")
        self.publish(signed(describe(commit=self.old))[:-1])
        self.refuse("isn't signed")
        self.assertEqual(self.calls(), [])

    def test_a_version_that_crashes_is_undone(self):
        self.start_service()
        self.release(broken="")
        self.assertIn("Going back", self.refuse("The update was undone"))
        self.assertEqual(self.running(), VERSION)
        self.assertFalse((self.app / "broken").exists())

    def test_failed_dependencies_are_undone(self):
        self.start_service()
        self.calls()
        self.release(unsyncable="")
        self.refuse("The update was undone")
        self.assertEqual(self.calls()[:2], ["uv sync --locked", "uv sync --locked"])
        self.assertEqual(self.running(), VERSION)

    def test_closing_the_terminal_undoes_it(self):
        self.release(slow="")
        command = subprocess.Popen([self.app / "run.sh", "update"], env=self.environment, text=True,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        while "uv" not in (self.home / "calls").read_text() and command.poll() is None:
            time.sleep(0.05)
        command.send_signal(signal.SIGHUP)
        output, _ = command.communicate(timeout=30)
        self.assertIn("it was interrupted", output)
        self.assertEqual(self.head(), self.old)

    def test_install_steps_run_again_when_they_change(self):
        self.start_service()
        self.calls()
        self.release(**{"deploy/70-natterpad.rules": "# new\n"})
        self.succeed()
        calls = self.calls()
        self.assertTrue(any(call.startswith("sudo install") for call in calls), calls)
        self.assertLess(calls.index("systemctl --user enable --now natterpad.service"),
                        calls.index("systemctl --user restart natterpad"))

    def test_a_stopped_service_stays_stopped(self):
        (self.home / "state").write_text("inactive\n")
        self.release()
        self.succeed()
        self.assertEqual(self.calls(), ["uv sync --locked"])

    def test_an_interrupted_update_is_put_back(self):
        new = self.release()
        git(self.app, "fetch", "--quiet", self.origin, f"+refs/tags/v{NEWER}:refs/natterpad/release")
        git(self.app, "update-ref", "refs/natterpad/previous", "HEAD")
        git(self.app, "merge", "--quiet", "--ff-only", new)
        self.refuse("Run natterpad update again")
        self.succeed()
        self.assertEqual(self.head(), new)
        git(self.app, "update-ref", "refs/natterpad/previous", self.old)
        git(self.app, "commit", "--quiet", "--allow-empty", "--message", "mine")
        self.refuse("new commits since", self.head())

    def test_being_offline_changes_nothing(self):
        self.github.close()
        self.refuse("GitHub could not be reached")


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
        quiet.serve(self.sessions)
        self.assertEqual(quiet.running_version(), VERSION)
        self.sessions.pause.assert_not_called()
        threading.Timer(0.5, phrase.set).start()
        with quiet.quiet():
            self.assertTrue(phrase.is_set())
            self.sessions.resume.assert_not_called()
        self.wait_for_resume()

    def test_a_command_that_is_killed_does_not_leave_dictation_paused(self):
        self.sessions.pause.return_value = False
        quiet.serve(self.sessions)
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
