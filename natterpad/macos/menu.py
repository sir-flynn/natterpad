"""The menu bar icon: shows the status, what is missing, and everything the user can do."""
import io
import logging
import subprocess
import threading
from collections.abc import Callable
from datetime import date
from pathlib import Path

import objc
from AppKit import (
    NSApplication, NSApplicationActivationPolicyAccessory, NSControlStateValueOff, NSControlStateValueOn, NSData,
    NSImage, NSMenu, NSMenuItem, NSObject, NSStatusBar, NSVariableStatusItemLength,
)
from PyObjCTools import AppHelper

from ..config import STATS_FILE
from ..dashboard import render
from ..desktop.icon import draw_icon
from ..desktop.look import Look
from ..names import create_names_file
from ..stats import load
from ..updates.manifest import notes_url
from ..version import Version
from . import command, login_item
from .notification import notify
from .paths import LOG_FILE, REPORT_FILE
from .permissions import Permission, missing

log = logging.getLogger(__name__)

_ICON_POINTS = 18


class MenuBar:
    """Implements Status. It may be used from any thread, and passes the work to the main one."""

    def __init__(self, on_restart: Callable[[], None], on_quit: Callable[[], None],
                 on_update: Callable[[], None]) -> None:
        self._on_restart = on_restart
        self._on_quit = on_quit
        self._on_update = on_update
        self._update: Version | None = None
        self._update_text = ""
        self._shown = (Look.BUSY, "Starting")
        self._lock = threading.Lock()
        self._app = NSApplication.sharedApplication()
        self._app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)  # no Dock icon
        self._delegate = _Delegate.alloc().init()
        self._delegate.owner = self
        self._app.setDelegate_(self._delegate)
        self._images = {look: _image(look) for look in Look}
        self._item = NSStatusBar.systemStatusBar().statusItemWithLength_(NSVariableStatusItemLength)
        menu = NSMenu.alloc().init()
        menu.setDelegate_(self._delegate)
        self._item.setMenu_(menu)
        self._draw(*self._shown)

    def run(self, on_ready: Callable[[], None]) -> None:
        """Blocks for ever. on_ready runs on its own thread once events are being handled."""
        start = threading.Thread(target=on_ready, name="engine", daemon=True).start
        AppHelper.callAfter(start)
        AppHelper.runEventLoop(installInterrupt=False)

    def show(self, look: Look, text: str, notify: bool = False) -> None:
        """The icon alone announces a change, so notify is not needed here."""
        with self._lock:
            self._shown = (look, text)
        AppHelper.callAfter(self._draw, look, text)

    def show_progress(self, text: str) -> None:
        self.show(Look.BUSY, text)

    def finish_listening(self, text: str) -> None:
        """Leaves a problem on show until the next key press."""
        if self._shown[0] is Look.LISTENING:
            self.show(Look.READY, text)

    def show_update(self, version: Version | None, busy: str = "") -> None:
        """Seen the next time that the menu opens."""
        self._update, self._update_text = version, busy

    def tell(self, text: str) -> None:
        notify(text)

    def quit(self) -> None:
        self._on_quit()

    def _draw(self, look: Look, text: str) -> None:
        button = self._item.button()
        button.setImage_(self._images[look])
        button.setToolTip_(f"Natterpad: {text}")
        button.setAccessibilityLabel_(f"Natterpad: {text}")

    def fill(self, menu: NSMenu) -> None:
        """Called each time the menu opens, so it always shows how things are now."""
        menu.removeAllItems()
        self._add(menu, self._shown[1])
        for permission in missing():
            self._add(menu, f"Allow {permission.page}…", lambda wanted=permission: _allow(wanted))
        version = self._update
        self._add(menu, self._update_text or (f"Update to {version}" if version else "Check for Updates"),
                  None if self._update_text else self._on_update)
        if version:
            self._add(menu, f"What's New in {version}", lambda: subprocess.run(["/usr/bin/open", notes_url(version)]))
        menu.addItem_(NSMenuItem.separatorItem())
        self._add(menu, "Stats", _show_stats)
        self._add(menu, "Settings", command.open_settings)
        self._add(menu, "Edit Names", lambda: _edit(create_names_file()))
        self._add(menu, "Open Log", lambda: _edit(LOG_FILE))
        menu.addItem_(NSMenuItem.separatorItem())
        if login_item.available():
            self._add(menu, "Start at Login", login_item.switch, ticked=login_item.is_on())
        if command.can_install():
            self._add(menu, "Add the natterpad Command to Terminal…", command.install)
        self._add(menu, "Restart", self._on_restart)
        self._add(menu, "Quit Natterpad", self._on_quit)

    def _add(self, menu: NSMenu, title: str, action: Callable[[], None] | None = None, ticked: bool = False) -> None:
        item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, "choose:" if action else None, "")
        item.setTarget_(self._delegate)
        item.setRepresentedObject_(action)
        item.setState_(NSControlStateValueOn if ticked else NSControlStateValueOff)
        menu.addItem_(item)


class _Delegate(NSObject):
    """Passes what AppKit reports on to the MenuBar."""

    owner = objc.ivar()

    def menuNeedsUpdate_(self, menu) -> None:
        self.owner.fill(menu)

    def choose_(self, item) -> None:
        """Off the main thread, because some actions wait for a program to finish."""
        threading.Thread(target=item.representedObject(), name="menu-action", daemon=True).start()

    def applicationShouldTerminate_(self, _app) -> int:
        """For logging out, and for other apps that ask Natterpad to quit."""
        self.owner.quit()
        return 1


def _image(look: Look) -> NSImage:
    data = io.BytesIO()
    draw_icon(look).save(data, "PNG")
    image = NSImage.alloc().initWithData_(NSData.dataWithData_(data.getvalue()))
    image.setSize_((_ICON_POINTS, _ICON_POINTS))
    return image


def _allow(permission: Permission) -> None:
    permission.request(again=True)
    permission.open_settings()


def _edit(path: Path) -> None:
    subprocess.run(["/usr/bin/open", "-t", str(path)])


def _show_stats() -> None:
    try:
        report = render(load(), date.today())
    except ValueError:
        report = f"The stats file is damaged: {STATS_FILE}"
    REPORT_FILE.write_text(report, encoding="utf-8")
    _edit(REPORT_FILE)
