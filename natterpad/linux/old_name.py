"""Moves a Linux install over from VibeKey, this project's old name.

To retire it, delete this file, its tests, and the lines that mention old_name in app.py, run.sh and install.sh.
"""
import os
import shutil
import subprocess
import sys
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
    return claim_instance(_OLD, "The old version, VibeKey, is still running. Stop it with: "
                                "systemctl --user stop vibekey. Then run ./install.sh")


def move_data() -> None:
    """Move settings, names and stats. Each move is one rename, so an interrupted run can just be repeated."""
    if _left_to_move():
        with claim_old_instance():
            for source, target in _left_to_move():
                source.rename(target)


def _left_to_move() -> list[tuple[Path, Path]]:
    """The whole folder if there is no new one yet, or else only the files that the new one lacks."""
    moves = []
    for old, new in _folders():
        if old.is_dir() and not os.path.lexists(new):
            moves.append((old, new))
        elif old.is_dir():
            moves += [(item, new / item.name) for item in old.iterdir() if not os.path.lexists(new / item.name)]
    return moves


def _folders() -> list[tuple[Path, Path]]:
    return [(new.with_name(_OLD), new) for new in sorted({config_dir(), STATS_FILE.parent})]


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
        _OLD_UNIT.unlink()
        print("Moved the old vibekey service to natterpad.")
    _report_leftovers()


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


def _report_leftovers() -> None:
    for old, new in _folders():
        for item in old.glob("*"):
            print(f"Kept {item}, because {new} already has its own.")
    if _OLD_RULE.exists():
        print(f"The old udev rule is no longer needed. Remove it with: sudo rm {_OLD_RULE}")


if __name__ == "__main__":
    try:
        move_install() if sys.argv[1:] == ["install"] else move_data()
    except (OSError, subprocess.CalledProcessError) as err:
        sys.exit(f"could not move VibeKey to Natterpad: {err}")
