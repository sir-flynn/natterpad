"""Makes the `natterpad` command available in Terminal."""
import logging
import os
import shlex
import subprocess
import sys
from pathlib import Path

from .paths import DATA_DIR, SETTINGS_SCRIPT, app_bundle

log = logging.getLogger(__name__)

_LINK = Path("/usr/local/bin/natterpad")  # in every terminal's PATH, but only administrators can add to it
_INSTALL = """on run argv
do shell script "mkdir -p /usr/local/bin && ln -sfn " & quoted form of item 1 of argv & \
" /usr/local/bin/natterpad" with prompt "Natterpad wants to add the natterpad command to Terminal." \
with administrator privileges
end run"""


def _program() -> Path | None:
    bundle = app_bundle()
    return bundle / "Contents/MacOS/natterpad-command" if bundle else None


def can_install() -> bool:
    """False when it is installed, and when another program has that name."""
    program = _program()
    if program is None or (_LINK.exists() and not _LINK.is_symlink()):
        return False
    return not _LINK.is_symlink() or os.readlink(_LINK) != str(program)


def install() -> None:
    result = subprocess.run(["/usr/bin/osascript", "-", str(_program())], input=_INSTALL, capture_output=True,
                            text=True)
    if result.returncode:
        log.warning("the natterpad command was not added: %s", result.stderr.strip())


def open_settings() -> None:
    """A Terminal window showing the settings, ready for the commands that change them."""
    program = [str(_program())] if app_bundle() else [sys.executable, "-m", "natterpad.cli"]
    folder = DATA_DIR / "bin"
    _write_script(folder / "natterpad", f'exec {shlex.join(program)} "$@"')
    _write_script(SETTINGS_SCRIPT, f"cd; PATH={shlex.quote(str(folder))}:$PATH; export PATH\n"
                                   'clear; natterpad settings; exec "${SHELL:-/bin/zsh}" -i')
    subprocess.run(["/usr/bin/open", str(SETTINGS_SCRIPT)])


def _write_script(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    path.chmod(0o700)
