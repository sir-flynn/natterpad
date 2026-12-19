"""Remembers which permissions this build has asked for, so that a refusal is respected."""
import hashlib
import json
import sys

from .paths import DATA_DIR

ASKED_FILE = DATA_DIR / "asked.json"


def this_build() -> str:
    """Changes with every build, because the program's signature covers the whole app."""
    with open(sys.executable, "rb") as program:
        return hashlib.file_digest(program, "sha256").hexdigest()


def already_asked(permission: str) -> bool:
    return _read().get(permission) == this_build()


def remember(permission: str) -> None:
    ASKED_FILE.parent.mkdir(parents=True, exist_ok=True)
    ASKED_FILE.write_text(json.dumps({**_read(), permission: this_build()}), encoding="utf-8")


def _read() -> dict:
    try:
        data = json.loads(ASKED_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}
