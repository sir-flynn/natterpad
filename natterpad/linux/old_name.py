"""Moves a Linux install over from VibeKey, this project's old name.

To retire it, delete this file, its tests, and the lines that mention old_name in app.py, run.sh and install.sh.
"""
import os
import shutil
import subprocess
import sys
from itertools import count
from pathlib import Path
from typing import TextIO

from ..config import STATS_FILE
from ..settings import config_dir
from .instance import claim_instance

_OLD = "vibekey"
_UNITS = config_dir().parent / "systemd/user"
_OLD_UNIT = _UNITS / "vibekey.service"
_OLD_LINK = Path.home() / ".local/bin/vibekey"
_OLD_RULE = Path("/etc/udev/rules.d/70-vibekey.rules")
_LAUNCHER = Path(__file__).parents[2] / "run.sh"


def claim_old_instance() -> TextIO:
    """Exit if the old version is running, and keep it from starting."""
    return claim_instance(_OLD, "VibeKey is still running, or left files to move. Stop dictation with: "
                                "systemctl --user stop vibekey natterpad. Then run ./install.sh")


def move_data() -> None:
    """Move settings, names and stats. Each step is one rename, so an interrupted run can just be repeated."""
    if _old_folders():
        with claim_old_instance():
            for old, new in _old_folders():
                _move_folder(old, new)
    ignored = [name for name in os.environ if name.startswith("VIBEKEY_")]
    if ignored:
        print(f"Ignoring {', '.join(ignored)}. Run ./install.sh, or rename to NATTERPAD_.", file=sys.stderr)


def _old_folders() -> list[tuple[Path, Path]]:
    folders = ((new.with_name(_OLD), new) for new in sorted({config_dir(), STATS_FILE.parent}))
    return [(old, new) for old, new in folders if old.is_dir()]


def _move_folder(old: Path, new: Path) -> None:
    """Newer files win. Old ones that they replace are set aside, so that they can't come back later."""
    if not os.path.lexists(new):
        old.rename(new)
        return
    for item in list(old.iterdir()):
        if not os.path.lexists(new / item.name):
            item.rename(new / item.name)
    aside = next(path for number in count(1) if not os.path.lexists(path := old.with_name(f"{_OLD}-old-{number}")))
    old.rename(aside)
    print(f"Natterpad already had its own files, so the old ones are kept in {aside}", file=sys.stderr)


def move_install() -> None:
    """Retire the old service and command. The old unit goes last, because it marks an unfinished move."""
    launchers = {str(_LAUNCHER)}
    launcher = _old_launcher()
    if launcher:
        launchers.add(launcher)
        subprocess.run(["systemctl", "--user", "disable", "--now", _OLD_UNIT.name], check=True)
        claim_old_instance().close()  # one started by hand may still be running
    move_data()
    if launcher:
        _copy_drop_ins()
    if _OLD_LINK.is_symlink() and os.readlink(_OLD_LINK) in launchers:
        _OLD_LINK.unlink()
    if launcher:
        _OLD_UNIT.unlink(missing_ok=True)  # systemctl has already removed a link
        print("Moved the old vibekey service to natterpad.")
    elif _OLD_UNIT.exists():
        print(f"Left {_OLD_UNIT} alone, because it was changed. If it starts this project, run: "
              "systemctl --user disable --now vibekey", file=sys.stderr)
    if _OLD_RULE.exists():
        print(f"The old udev rule is no longer needed. Remove it with: sudo rm {_OLD_RULE}")


def _old_launcher() -> str | None:
    """The run.sh that the old service starts, or None if there is no such service of ours."""
    if not _OLD_UNIT.is_file():
        return None
    for line in _OLD_UNIT.read_text().splitlines():
        if line.startswith("ExecStart=") and line.endswith("/run.sh"):
            return line.removeprefix("ExecStart=")
    return None


def _copy_drop_ins() -> None:
    """Copy the user's changes to the service, with the new names of the environment variables."""
    old, new = (_UNITS / f"{name}.service.d" for name in (_OLD, "natterpad"))
    for source in old.glob("*.conf"):
        target = new / source.name
        if target.exists():
            continue
        new.mkdir(exist_ok=True)
        temporary = target.with_suffix(".tmp")
        temporary.touch(mode=0o600)
        temporary.write_bytes(source.read_bytes().replace(b"VIBEKEY_", b"NATTERPAD_"))
        shutil.copymode(source, temporary)
        temporary.replace(target)


if __name__ == "__main__":
    try:
        move_install() if sys.argv[1:] == ["install"] else move_data()
    except (OSError, subprocess.CalledProcessError) as err:
        sys.exit(f"could not move VibeKey to Natterpad: {err}")
