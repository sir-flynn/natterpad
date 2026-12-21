"""Going back to the old version after `natterpad update` fails or is cut short."""
import shutil
import signal
import subprocess
import sys
import unittest
import zipfile
from pathlib import Path

from natterpad.version import VERSION
from tests.linux_update_case import FORGET, RESTART, RESYNC, ROOT, SUDO, SYNC, LinuxUpdateCase, git
from tests.update_case import NEWER

if sys.platform == "linux":
    from natterpad.linux.signals import ENDINGS


@unittest.skipUnless(sys.platform == "linux", "Linux only")
class RollbackTest(LinuxUpdateCase):
    def assert_put_back(self):
        self.assertEqual(self.head(), self.old)
        self.assertEqual(git(self.app, "status", "--porcelain"), "")
        self.assertEqual(git(self.app, "for-each-ref", "refs/natterpad/previous"), "")

    def test_a_version_that_crashes_is_undone(self):
        self.start_service()
        self.release(broken="")
        self.assertIn("Going back", self.refuse("The update was undone"))
        self.assertEqual(self.running(), VERSION)
        self.assert_put_back()

    def test_failed_dependencies_are_undone(self):
        self.start_service()
        self.calls()
        self.release(unsyncable="")
        self.refuse("The update was undone")
        self.assertEqual(self.calls(), [SYNC, RESYNC, *RESTART])
        self.assertEqual(self.running(), VERSION)
        self.assert_put_back()

    def test_any_signal_undoes_it_and_more_of_them_do_not_stop_that(self):
        self.script(self.home / "stubs/uv", f'echo uv "$@" >> {self.home}/calls\n'
                                            f'[ -n "$3" ] && exec sleep 2\nexec sleep 30')
        self.release()
        for ending in ENDINGS:
            with self.subTest(ending):
                self.calls()
                command = self.start_update(until=SYNC)
                command.send_signal(ending)
                self.wait_for_call(RESYNC, command)
                for again in (*ENDINGS, signal.SIGTSTP):
                    command.send_signal(again)
                output, _ = command.communicate(timeout=30)
                self.assertIn("it was interrupted", output)
                self.assertIn("The update was undone", output)
                self.assert_put_back()

    def test_failed_install_steps_are_undone_and_dictation_comes_back(self):
        self.start_service()
        self.calls()
        self.script_sudo(f'[ "$1" != install ] || [ -e {self.home}/allowed ]')
        self.release(**{"deploy/70-natterpad.rules": "# new\n"})
        self.refuse(f"Going back to {VERSION} isn't finished: install.sh failed")
        calls = self.calls()
        self.assertEqual(calls[:2], [SUDO, SYNC])
        self.assertEqual(calls[-3:], [*RESTART, FORGET], "it runs again although install.sh failed")
        self.assertEqual(self.running(), VERSION)

        (self.home / "allowed").touch()
        result = self.update()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        calls = self.calls()
        self.assertEqual(calls[0], RESYNC)
        self.assertTrue(calls[1].startswith("sudo install"), "install.sh isn't forgotten")

    def test_an_old_version_that_does_not_start_is_said(self):
        self.start_service()
        (self.home / "broken").touch()
        self.release()
        self.refuse(f"Natterpad {VERSION} was put back, but it doesn't start")

    def test_an_update_after_a_power_cut_puts_things_back_first(self):
        self.start_service()
        new = self.release()
        self.interrupt_after_the_move(new)
        self.calls()
        self.assertIn("was cut short", self.succeed())
        self.assertEqual(self.calls(), [RESYNC, *RESTART, SYNC, *RESTART])
        self.assertEqual(self.head(), new)
        self.assertEqual(self.running(), NEWER)

    def test_lost_notes_are_made_up_for(self):
        self.start_service()
        new = self.release()
        for damage in (Path.unlink, lambda path: path.write_text(""), lambda path: path.write_text('{"version": ')):
            git(self.app, "reset", "--quiet", "--hard", self.old)
            self.interrupt_after_the_move(new, service=False)
            damage(self.app / ".git/natterpad-update.json")
            self.calls()
            self.succeed()
            calls = self.calls()
            self.assertEqual(calls[0], RESYNC)
            self.assertTrue(calls[1].startswith("sudo install"), "install.sh may have been cut short")
            self.assertLess(calls.index(RESTART[0]), calls.index(SYNC), "the old version ran again first")

    def test_a_move_that_stopped_halfway_is_undone(self):
        """As if git was killed: some files are new, one is half written, one is gone, and HEAD is still old."""
        new = self.release(extra="new", another="new as well")
        self.interrupt_after_the_move(new, service=False)
        git(self.app, "update-ref", "refs/heads/main", self.old)
        (self.app / "another").write_text("new as")
        (self.app / "natterpad/version.py").unlink()
        (self.app / ".git/index.lock").touch()
        (self.home / "unsyncable").touch()
        self.refuse("isn't finished: uv failed")
        self.assertEqual(git(self.app, "status", "--porcelain"), "")
        self.assertFalse((self.app / "extra").exists())
        (self.home / "unsyncable").unlink()
        self.succeed()
        self.assertEqual(self.head(), new)

    def test_the_users_later_work_is_left_alone(self):
        new = self.release(extra="new")
        self.interrupt_after_the_move(new, service=False)
        (self.app / "extra").write_text("mine")
        self.refuse("move them elsewhere: extra", new)
        self.assertEqual((self.app / "extra").read_text(), "mine")
        git(self.app, "checkout", "--quiet", "extra")
        git(self.app, "commit", "--quiet", "--allow-empty", "--message", "mine")
        self.refuse("new commits since", self.head())

    def test_going_back_needs_no_packages(self):
        """Because an interrupted update may have broken them."""
        subprocess.run([sys.executable, "-S", "-E", "-c", "import natterpad.linux.recovery"], cwd=ROOT, check=True)


@unittest.skipUnless(sys.platform == "linux" and shutil.which("uv"), "Linux with uv")
class RealUvTest(LinuxUpdateCase):
    """With the real uv, and a package that is another version in the new release.

    The versions differ in length, as Python would take files of the same size and second for the same file.
    """

    def setUp(self):
        super().setUp()
        uv = self.home / "stubs/uv"
        uv.unlink()
        uv.symlink_to(shutil.which("uv"))
        shutil.rmtree(self.app / ".venv")
        self.environment |= {
            "UV_OFFLINE": "1", "UV_CACHE_DIR": str(self.home / "cache"), "UV_NO_CONFIG": "1",
            "UV_PYTHON": str(Path(sys.executable).resolve()), "UV_PYTHON_DOWNLOADS": "never",
            # What the app itself needs.
            "PYTHONPATH": next(path for path in sys.path if path.endswith("site-packages"))}
        self.old = self.commit_with_package("1.0")
        git(self.app, "pull", "--quiet", self.origin, "main")
        subprocess.run([uv, "sync", "--locked"], cwd=self.app, env=self.environment, check=True, capture_output=True)
        self.assertEqual(self.package(), "1.0")

    def commit_with_package(self, version, app_version=VERSION, **files):
        name = f"croak-{version}-py3-none-any.whl"
        information = f"croak-{version}.dist-info"
        with zipfile.ZipFile(self.origin / name, "w") as wheel:
            wheel.writestr("croak.py", f'VERSION = "{version}"\n')
            wheel.writestr(f"{information}/METADATA", f"Metadata-Version: 2.1\nName: croak\nVersion: {version}\n")
            wheel.writestr(f"{information}/WHEEL", "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n")
            wheel.writestr(f"{information}/RECORD", f"croak.py,,\n{information}/METADATA,,\n{information}/WHEEL,,\n"
                                                    f"{information}/RECORD,,\n")
        (self.origin / "pyproject.toml").write_text(
            f'[project]\nname = "natterpad"\nversion = "{app_version}"\nrequires-python = ">=3.12"\n'
            f'dependencies = ["croak"]\n[tool.uv.sources]\ncroak = {{ path = "{name}" }}\n')
        subprocess.run([self.home / "stubs/uv", "lock"], cwd=self.origin, env=self.environment, check=True,
                       capture_output=True)
        if app_version != VERSION:
            return self.release(app_version, **files)
        git(self.origin, "add", "--all")
        git(self.origin, "commit", "--quiet", "--message", "a package")
        return git(self.origin, "rev-parse", "HEAD")

    def package(self):
        return subprocess.run([self.app / ".venv/bin/python", "-c", "import croak; print(croak.VERSION)"],
                              env=self.environment, capture_output=True, text=True).stdout.strip()

    def test_the_old_package_comes_back_with_the_old_version(self):
        self.start_service()
        self.commit_with_package("2.0.0", NEWER, broken="")
        self.refuse("The update was undone")
        self.assertEqual(self.package(), "1.0")
        self.assertEqual(self.running(), VERSION)

    def test_a_half_installed_package_is_repaired(self):
        new = self.commit_with_package("2.0.0", NEWER)
        self.interrupt_after_the_move(new, service=False)
        subprocess.run([self.home / "stubs/uv", "sync", "--locked"], cwd=self.app, env=self.environment, check=True,
                       capture_output=True)
        next((self.app / ".venv").rglob("croak.py")).unlink()
        self.succeed()
        self.assertEqual(self.package(), "2.0.0")


if __name__ == "__main__":
    unittest.main()
