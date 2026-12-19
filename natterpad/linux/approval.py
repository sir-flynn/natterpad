"""Asks for the password that install.sh needs, and takes the approval back afterwards."""
import shutil
import subprocess
from pathlib import Path

from .steps import run


class Approval:
    """sudo remembers a password for some minutes. One that the user gave before is left alone."""

    def __init__(self) -> None:
        self._ours = False

    def ask(self, folder: Path) -> None:
        if shutil.which("sudo"):
            self._ours = subprocess.run(["sudo", "-n", "-v"], capture_output=True).returncode != 0
        run(folder, "sudo", "-v")

    def drop(self) -> None:
        if self._ours:
            self._ours = False
            subprocess.run(["sudo", "-k"])
