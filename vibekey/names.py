"""Names that are always written one way. A names.txt in the user's settings replaces the defaults."""
import logging
import os
import sys
from pathlib import Path

log = logging.getLogger(__name__)

DEFAULT_NAMES = ("scOS", "WhatsApp", "VibeKey", "GitHub", "YouTube")


def names_file() -> Path:
    if sys.platform == "win32":
        return Path(os.environ["APPDATA"], "VibeKey", "names.txt")
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config", "vibekey", "names.txt")


def load_names() -> tuple[str, ...]:
    """One name per line. Blank lines and lines starting with # are ignored."""
    path = names_file()
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return DEFAULT_NAMES
    except (OSError, UnicodeError) as err:
        log.warning("cannot read %s (%s); using the default names", path, type(err).__name__)
        return DEFAULT_NAMES
    lines = (line.strip() for line in text.splitlines())
    return tuple(line for line in lines if line and not line.startswith("#"))
