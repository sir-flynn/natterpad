"""The tray icon: shows the status, opens the names and the log, restarts and quits."""
import os
from collections.abc import Callable
from datetime import date
from enum import Enum

import pystray

from ..config import STATS_FILE
from ..names import DEFAULT_NAMES, names_file
from ..report import render
from ..stats import load
from .icon import draw_icon
from .paths import LOG_FILE, REPORT_FILE

_NAMES_HELP = "# One name per line, written exactly as it should be typed. Restart VibeKey to apply changes."


class Colour(Enum):
    BUSY = "#6b7280"
    READY = "#15803d"
    LISTENING = "#dc2626"
    PROBLEM = "#d97706"


class Tray:
    def __init__(self, on_restart: Callable[[], None], on_quit: Callable[[], None]) -> None:
        self._images = {colour: draw_icon(colour.value) for colour in Colour}
        self._shown = (Colour.BUSY, "Starting")
        self._icon = pystray.Icon("VibeKey", self._images[Colour.BUSY], "VibeKey: Starting", pystray.Menu(
            pystray.MenuItem(lambda _item: self._shown[1], None, enabled=False),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Stats", lambda: _show_stats()),
            pystray.MenuItem("Edit names", lambda: _edit_names()),
            pystray.MenuItem("Open log", lambda: os.startfile(LOG_FILE), default=True),
            pystray.MenuItem("Restart", lambda: on_restart()),
            pystray.MenuItem("Quit", lambda: on_quit()),
        ))

    def run(self, on_ready: Callable[[], None]) -> None:
        """Blocks for ever. on_ready runs on its own thread once the icon exists."""
        def setup(icon: pystray.Icon) -> None:
            icon.visible = True
            on_ready()

        self._icon.run(setup)

    def hide(self) -> None:
        """Windows leaves a dead icon behind unless it is removed before the process ends."""
        self._icon.visible = False

    def show_progress(self, text: str) -> None:
        """Changes only the tooltip, because refreshing the menu closes it."""
        title = f"VibeKey: {text}"
        if title != self._icon.title:
            self._icon.title = title

    def show(self, colour: Colour, text: str, notify: bool = False) -> None:
        if (colour, text) == self._shown:
            return
        if colour != self._shown[0]:
            self._icon.icon = self._images[colour]
        self._shown = (colour, text)
        self._icon.title = f"VibeKey: {text}"
        self._icon.update_menu()
        if notify:
            self._icon.notify(text, "VibeKey")

    def finish_listening(self, text: str) -> None:
        """Leaves a problem on show until the next key press."""
        if self._shown[0] is Colour.LISTENING:
            self.show(Colour.READY, text)


def _show_stats() -> None:
    try:
        report = render(load(), date.today())
    except ValueError:
        report = f"The stats file is damaged: {STATS_FILE}"
    REPORT_FILE.write_text(report, encoding="utf-8")
    os.startfile(REPORT_FILE)


def _edit_names() -> None:
    path = names_file()
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join([_NAMES_HELP, *DEFAULT_NAMES, ""]), encoding="utf-8")
    os.startfile(path)
