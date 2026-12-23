"""Saves a small file in one step, so that a crash or a full disk leaves the old one."""
import os
from pathlib import Path


def replace_file(path: Path, text: str, mode: int = 0o600) -> None:
    """Only this user can read it, unless mode says otherwise."""
    temporary = path.with_suffix(".tmp")
    temporary.unlink(missing_ok=True)  # one that a crash left, or a link that leads elsewhere
    with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as file:
        file.write(text)
    os.chmod(temporary, mode)
    os.replace(temporary, path)
