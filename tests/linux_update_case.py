"""A temporary home to run `natterpad update` in, with stand-ins for GitHub, systemctl, sudo and uv.

Nothing real is touched. The service is a small program that answers as the real one does.
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import time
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
from pathlib import Path
from types import SimpleNamespace
from natterpad.linux.quiet_server import serve
from natterpad.sessions import Sessions
class Noted(Sessions):
    def pause(self):
        Path(sys.argv[2], "paused").touch()
        return super().pause()
serve(Noted(SimpleNamespace(busy=False)))
time.sleep(60)
"""
# Keeps the number of crashes in a file. A version with a file called "broken" in it never gets ready.
_SYSTEMCTL = """broken() {{ [ -e {app}/broken ] || [ -e {home}/broken ]; }}
echo systemctl "$@" >> {home}/calls
[ ! -e {home}/unreachable ] || exit 0  # it says nothing, as without a session bus
case "$2" in
  show) case "$*" in
    *ActiveState*) cat {home}/state ;;
    *NRestarts*) [ -s {home}/started ] && broken && echo x >> {home}/crashes
      wc -l < {home}/crashes ;;
  esac ;;
  restart) [ -s {home}/pid ] && kill $(cat {home}/pid); rm -f {home}/run/natterpad.sock
    echo yes > {home}/started
    broken || {{ {python} {home}/service.py {app} {home} > /dev/null 2>&1 &
      echo $! > {home}/pid; }} ;;
esac
"""
_UV = """echo uv "$@" >> {home}/calls
[ ! -e {home}/unsyncable ] || exit 1
[ ! -e {app}/unsyncable ] || exit 1
[ ! -e {app}/slow ] || exec sleep 60
"""


def git(folder, *arguments):
    identity = ("-c", "user.name=Test", "-c", "user.email=test@example.com", "-c", "commit.gpgsign=false",
                "-c", "tag.gpgsign=false")
    return subprocess.run(["git", "-C", folder, *identity, *arguments], check=True, capture_output=True,
                          text=True).stdout.strip()


SUDO, FORGET = "sudo -v", "sudo -k"
SYNC, RESYNC = "uv sync --locked", "uv sync --locked --reinstall"
RESTART = ["systemctl --user daemon-reload", "systemctl --user restart natterpad"]


class LinuxUpdateCase(UpdateCase):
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
        self.script_sudo(f"[ ! -e {self.home}/refused ]")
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

    def script_sudo(self, outcome):
        """The question whether there is an approval already isn't noted. The answer is a file."""
        self.script(self.home / "stubs/sudo", f'[ "$1" != -n ] || exec test -e {self.home}/approved\n'
                                              f'echo sudo "$@" >> {self.home}/calls\n{outcome}')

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

    def start_update(self, until):
        """Returns the running command once the stand-ins have noted this call."""
        command = subprocess.Popen([self.app / "run.sh", "update"], env=self.environment, text=True,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.addCleanup(command.stdout.close)
        self.wait_for_call(until, command)
        return command

    def wait_for_call(self, call, command):
        deadline = time.monotonic() + 30
        while call not in (self.home / "calls").read_text().splitlines():
            self.assertIsNone(command.poll(), f"it ended before {call}")
            self.assertLess(time.monotonic(), deadline, f"no {call}")
            time.sleep(0.02)

    def interrupt_after_the_move(self, new, service=True):
        """Leave things as a power cut would once the files have changed."""
        git(self.app, "fetch", "--quiet", self.origin, f"+{new}:refs/natterpad/release")
        (self.app / ".git/natterpad-update.json").write_text(
            json.dumps({"version": VERSION, "running": service, "install": False}))
        git(self.app, "update-ref", "refs/natterpad/previous", "HEAD")
        git(self.app, "merge", "--quiet", "--ff-only", new)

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
