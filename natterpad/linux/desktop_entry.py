"""Tells the desktop the name and icon of the stats window, which Wayland takes from an installed file.

Natterpad writes it when it starts, so it is also there after an update, and stays right if the folder was moved.
"""
import logging
import os
import re
from pathlib import Path

from ..desktop.icon import draw_app_icon
from ..version import VERSION
from .programs import APP_ID, ROOT, STATS_WINDOW

log = logging.getLogger(__name__)

_PLAIN = re.compile(r"[A-Za-z0-9/._+-]+")  # as in install.sh; other characters would need two kinds of quotes


def add_entry() -> None:
    """Never raises, as it only matters for how the window looks."""
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    entry, icon = data / f"applications/{APP_ID}.desktop", data / "natterpad/icon.png"
    if not _PLAIN.fullmatch(str(ROOT)):
        return
    text = _entry(icon)
    try:
        if icon.exists() and entry.exists() and entry.read_text(encoding="utf-8") == text:
            return
        icon.parent.mkdir(parents=True, exist_ok=True)
        draw_app_icon().save(icon)
        entry.parent.mkdir(parents=True, exist_ok=True)
        temporary = entry.with_suffix(".tmp")
        temporary.write_text(text, encoding="utf-8")
        temporary.replace(entry)  # last, as it says that the icon is there
    except (OSError, ValueError) as err:
        log.warning("the stats window will have no icon: %s", err)


def _entry(icon: Path) -> str:
    """Hidden from the list of apps, as the toad's menu opens the window. The version renews the icon."""
    return f"""[Desktop Entry]
Type=Application
Name=Natterpad stats
Icon={icon}
Exec={' '.join(STATS_WINDOW)}
Path={ROOT}
NoDisplay=true
StartupWMClass={APP_ID}
X-Natterpad-Version={VERSION}
"""
