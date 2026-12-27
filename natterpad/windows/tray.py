"""The tray icon: shows the status, opens the settings, names and log, restarts and quits."""
import logging
import os
import subprocess
import sys
import threading
from collections.abc import Callable
from pathlib import Path

import pystray

from ..battery import Battery
from ..desktop.clicks import Page
from ..desktop.icon import draw_icon
from ..desktop.look import Look, with_battery
from ..names import create_names_file
from ..updates.manifest import notes_url
from ..version import Version
from .environment import fresh_environment
from .paths import LOG_FILE
from .stats_window import StatsWindow

log = logging.getLogger(__name__)


class Tray:
    def __init__(self, on_restart: Callable[[], None], on_quit: Callable[[], None],
                 on_update: Callable[[], None]) -> None:
        self._lock = threading.RLock()
        self._images = {look: draw_icon(look) for look in Look}
        self._shown = (Look.BUSY, "Starting")
        self._battery: Battery | None = None
        self._drawn = Look.BUSY
        self._update: Version | None = None
        self._update_text = ""
        self._suggestions = 0
        self._window = StatsWindow(_open_file)
        self._icon = pystray.Icon("Natterpad", self._images[Look.BUSY], "Natterpad: Starting", pystray.Menu(
            pystray.MenuItem(lambda _item: self._shown[1], None, enabled=False),
            pystray.MenuItem(lambda _item: f"Keypad battery: {self._battery}", None, enabled=False,
                             visible=lambda _item: self._battery is not None),
            pystray.MenuItem(lambda _item: self._update_label(), lambda: on_update(),
                             enabled=lambda _item: not self._update_text),
            pystray.MenuItem(lambda _item: f"What's new in {self._update}",
                             lambda: os.startfile(notes_url(self._update)),
                             visible=lambda _item: self._update is not None),
            pystray.MenuItem(lambda _item: f"Answer a question ({self._suggestions})…",
                             lambda: self._window.open(Page.NAMES), visible=lambda _item: self._suggestions > 0),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Stats", lambda: self._window.open(Page.STATS), default=True),
            pystray.MenuItem("Settings", lambda: self._window.open(Page.SETTINGS)),
            pystray.MenuItem("Open log", lambda: os.startfile(LOG_FILE)),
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
        title = f"Natterpad: {text}"
        if title != self._icon.title:
            self._icon.title = title

    def show(self, look: Look, text: str, notify: bool = False) -> None:
        """Never raises: a trouble with the icon must not leave a recording running."""
        with self._lock:
            if (look, text) == self._shown:
                return
            self._shown = (look, text)
            try:
                self._draw()
                self._icon.title = f"Natterpad: {text}"
                self._icon.update_menu()
                if notify:
                    self._icon.notify(text, "Natterpad")
            except Exception:
                log.exception("could not update the tray icon")

    def show_battery(self, battery: Battery) -> None:
        with self._lock:
            self._battery = battery
            self._draw()
            self._icon.update_menu()

    def _draw(self) -> None:
        look = with_battery(self._shown[0], self._battery)
        if look is not self._drawn:
            self._icon.icon, self._drawn = self._images[look], look

    def show_update(self, version: Version | None, busy: str = "") -> None:
        with self._lock:
            self._update, self._update_text = version, busy
            try:
                self._icon.update_menu()
            except Exception:
                log.exception("could not update the tray icon's menu")

    def show_suggestions(self, count: int) -> None:
        with self._lock:
            self._suggestions = count
            try:
                self._icon.update_menu()
            except Exception:
                log.exception("could not update the tray icon's menu")

    def _update_label(self) -> str:
        return self._update_text or (f"Update to {self._update}" if self._update else "Check for updates")

    def tell(self, text: str) -> None:
        with self._lock:
            try:
                self._icon.notify(text, "Natterpad")
            except Exception:
                log.exception("could not show a notification")

    def ask(self) -> None:
        self._window.open(Page.QUESTION)

    def finish_listening(self, text: str) -> None:
        """Leaves a problem on show until the next key press."""
        if self._shown[0] is Look.LISTENING:
            self.show(Look.READY, text)


def _open_file(what: str) -> None:
    if what == "names":
        os.startfile(create_names_file())
    else:
        _open_console()


def _open_console() -> None:
    """A console showing the settings, ready for the commands that change them."""
    command = Path(sys.executable).with_name("bin") / "natterpad.cmd"
    console = Path(os.environ["SystemRoot"], "System32", "cmd.exe")  # not whichever cmd is found first
    subprocess.Popen(f'"{console}" /k ""{command}" settings"', executable=str(console), cwd=Path.home(),
                     creationflags=subprocess.CREATE_NEW_CONSOLE,
                     env={**fresh_environment(), "PATH": f"{command.parent};{os.environ['PATH']}"})
