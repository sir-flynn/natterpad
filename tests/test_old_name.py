"""The move from VibeKey, in a temporary home with stand-ins for systemctl and sudo. Nothing real is touched."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

if sys.platform == "linux":
    import fcntl

ROOT = Path(__file__).parents[1]
DROP_IN = "[Service]\nEnvironment=CUDA_VISIBLE_DEVICES=1\nEnvironment=VIBEKEY_MODEL=base.en\n"


@unittest.skipUnless(sys.platform == "linux", "Linux only")
class OldNameTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        self.config, self.state = self.home / ".config", self.home / ".local/state"
        self.units, self.commands = self.config / "systemd/user", self.home / ".local/bin"
        self.calls = self.home / "calls"
        self.app = self.home / "app"
        stubs, runtime = self.home / "stubs", self.home / "runtime"
        for item in (self.units, self.commands, self.state, stubs, runtime, self.app / ".venv/bin"):
            item.mkdir(parents=True)
        for name in ("systemctl", "sudo"):
            self.script(stubs / name, f'echo {name} "$@" >> {self.calls}')
        self.calls.touch()
        for name in ("install.sh", "run.sh", "deploy", "natterpad"):
            copy = shutil.copytree if (ROOT / name).is_dir() else shutil.copy
            copy(ROOT / name, self.app / name)
        # Runs the move and the command, but can only name the daemon.
        self.script(self.app / ".venv/bin/python",
                    f'[[ $2 == natterpad ]] && {{ echo daemon; exit; }}\nexec {sys.executable} "$@"')
        self.lock = runtime / "vibekey.lock"
        self.environment = {"HOME": str(self.home), "XDG_RUNTIME_DIR": str(runtime),
                            "PATH": f"{stubs}:/usr/bin:/bin"}

    def script(self, path, text):
        path.write_text(f"#!/bin/bash\n{text}\n")
        path.chmod(0o755)

    def run_script(self, path, *arguments):
        return subprocess.run([path, *arguments], env=self.environment, capture_output=True, text=True, timeout=60)

    def succeed(self, path, *arguments):
        result = self.run_script(path, *arguments)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def old_data(self):
        for folder, name, text in ((self.config, "settings.json", '{"talk-key": "F15"}'),
                                   (self.config, "names.txt", "Ada\n"),
                                   (self.state, "stats.json", json.dumps({"days": {}, "hours": [0] * 24, "wpm": 55}))):
            path = folder / "vibekey" / name
            path.parent.mkdir(exist_ok=True, mode=0o700)
            path.write_text(text)
            path.chmod(0o600)

    def old_install(self):
        self.old_data()
        (self.units / "vibekey.service").write_text(f"[Service]\nExecStart={self.app}/run.sh\n")
        drop_in = self.units / "vibekey.service.d/gpu.conf"
        drop_in.parent.mkdir()
        drop_in.write_text(DROP_IN)
        drop_in.chmod(0o640)
        (self.commands / "vibekey").symlink_to(self.app / "run.sh")

    def check_moved(self):
        self.assertIn("F15", (self.config / "natterpad/settings.json").read_text())
        self.assertEqual((self.config / "natterpad/names.txt").read_text(), "Ada\n")
        stats = self.state / "natterpad/stats.json"
        self.assertIn('"wpm": 55', stats.read_text())
        self.assertEqual((stats.stat().st_mode & 0o777, stats.parent.stat().st_mode & 0o777), (0o600, 0o700))
        self.assertFalse((self.config / "vibekey").exists() or (self.state / "vibekey").exists())

    def test_any_command_moves_the_data_once(self):
        self.old_data()
        for _ in range(2):
            self.assertIn("F15", self.succeed(self.app / "run.sh", "settings"))
            self.check_moved()

    def test_daemon_moves_the_data_before_it_starts(self):
        self.old_data()
        self.assertEqual(self.succeed(self.app / "run.sh"), "daemon\n")
        self.check_moved()

    def test_interrupted_move_is_finished(self):
        self.old_data()
        (self.config / "vibekey").rename(self.config / "natterpad")
        self.succeed(self.app / "run.sh", "names")
        self.check_moved()

    def test_newer_data_is_kept(self):
        self.old_data()
        new = self.config / "natterpad/settings.json"
        new.parent.mkdir()
        new.write_text('{"talk-key": "F16"}')
        for _ in range(2):
            self.assertIn("F16", self.succeed(self.app / "run.sh", "settings"))
        self.assertEqual((new.parent / "names.txt").read_text(), "Ada\n")
        self.assertIn("F15", (self.config / "vibekey-old-1/settings.json").read_text())
        self.assertFalse((self.config / "vibekey").exists())
        new.unlink()
        self.assertRegex(self.succeed(self.app / "run.sh", "settings"), r"\n  talk-key +F13")

    def test_old_variables_are_not_ignored_silently(self):
        self.environment["VIBEKEY_STATS"] = "off"
        self.assertIn("VIBEKEY_STATS", self.run_script(self.app / "run.sh").stderr)

    def test_nothing_moves_while_the_old_version_runs(self):
        self.old_install()
        with self.lock.open("w") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            for script in ("run.sh", "install.sh"):
                result = self.run_script(self.app / script)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("still running", result.stderr)
        self.assertTrue((self.state / "vibekey/stats.json").exists())
        self.assertTrue((self.units / "vibekey.service").exists())
        self.assertNotIn("natterpad.service\n", self.calls.read_text())

    def test_install_replaces_the_old_service(self):
        self.old_install()
        self.succeed(self.app / "install.sh")
        self.check_moved()
        self.assertFalse((self.units / "vibekey.service").exists())
        self.assertFalse((self.commands / "vibekey").is_symlink())
        self.assertEqual((self.commands / "natterpad").readlink(), self.app / "run.sh")
        self.assertIn(f"ExecStart={self.app}/run.sh\n", (self.units / "natterpad.service").read_text())
        drop_in = self.units / "natterpad.service.d/gpu.conf"
        self.assertEqual(drop_in.read_text(), DROP_IN.replace("VIBEKEY", "NATTERPAD"))
        self.assertEqual(drop_in.stat().st_mode & 0o777, 0o640)
        calls = self.calls.read_text()
        self.assertLess(calls.index("disable --now vibekey.service"), calls.index("enable --now natterpad.service"))

        drop_in.write_text("[Service]\n")
        with self.lock.open("w") as held:  # as Natterpad does while it runs
            fcntl.flock(held, fcntl.LOCK_EX)
            self.succeed(self.app / "install.sh")
        self.assertEqual(drop_in.read_text(), "[Service]\n")
        self.assertEqual(self.calls.read_text().count("disable"), 1)

    def test_install_is_finished_after_an_interruption(self):
        self.old_install()
        blocked = self.config / "natterpad"
        blocked.symlink_to(self.home / "missing")
        self.config.chmod(0o500)
        self.addCleanup(self.config.chmod, 0o700)
        self.assertNotEqual(self.run_script(self.app / "install.sh").returncode, 0)
        self.assertTrue((self.units / "vibekey.service").exists())
        self.config.chmod(0o700)
        blocked.unlink()
        self.succeed(self.app / "install.sh")
        self.check_moved()
        self.assertTrue((self.units / "natterpad.service.d/gpu.conf").exists())

    def test_other_peoples_files_are_left_alone(self):
        unit, link = self.units / "vibekey.service", self.commands / "vibekey"
        unit.write_text("[Service]\nExecStart=/usr/bin/other\n")
        link.symlink_to("/usr/bin/other")
        self.assertIn("alone", self.run_script(self.app / "install.sh").stderr)
        self.assertTrue(unit.exists() and link.is_symlink())
        self.assertNotIn("vibekey", self.calls.read_text())

    def test_command_link_never_starts_the_daemon(self):
        for name in ("natterpad", "vibekey"):
            link = self.commands / name
            link.symlink_to(self.app / "run.sh")
            self.assertNotIn("daemon", self.run_script(link).stdout)


if __name__ == "__main__":
    unittest.main()
