"""The stats, in a window of their own. Run as a script by the system Python, which has GTK.

It is given the id that the desktop knows it by, and the command that draws them, see stats_picture.py. There is one
window at a time: running this again brings it to the front. While it is open, it follows the figures.
"""
import base64
import json
import os
import subprocess
import sys
import threading
from datetime import date

import gi

gi.require_version("Gdk", "4.0")
gi.require_version("Graphene", "1.0")
gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gio, GLib, Graphene, Gtk  # noqa: E402

_BARS = 100  # points, more than the title bar and the desktop's own bars need
_CHECK_MS = 250


class Details(Gtk.Widget):
    """Lies over the picture, and shows the details of whatever the pointer is over."""

    def __init__(self) -> None:
        super().__init__(can_target=False)
        self._tips: list = []
        self._scale = 1.0
        self._pointer: tuple[float, float] | None = None  # in points, while it is over the picture
        self._shown: tuple | None = None

    def fill(self, tips: list, scale: float) -> None:
        """scale is how many pixels of the picture there are to a point. The pointer may be resting on a bar."""
        self._tips, self._scale = tips, scale
        self.point(self._pointer)

    def point(self, pointer: tuple[float, float] | None) -> None:
        self._pointer = pointer
        tip = self._find(*pointer) if pointer else None
        if tip is not self._shown:
            self._shown = tip
            self.queue_draw()

    def _find(self, x: float, y: float) -> tuple | None:
        x, y = x * self._scale, y * self._scale
        return next((tip for tip in self._tips if tip[0][0] <= x < tip[0][2] and tip[0][1] <= y < tip[0][3]), None)

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:
        if self._shown:
            _, corner, picture = self._shown
            place = (*corner, picture.get_width(), picture.get_height())
            snapshot.append_texture(picture, Graphene.Rect().init(*(pixels / self._scale for pixels in place)))


class StatsView(Gtk.Overlay):
    """The picture, its text for screen readers, and the details."""

    def __init__(self) -> None:
        super().__init__()
        self._room = Gtk.Box()  # the picture itself would ask for as many points as it has pixels
        self._picture = Gtk.Picture()
        self._details = Details()
        pointer = Gtk.EventControllerMotion()
        for event in ("enter", "motion"):
            pointer.connect(event, lambda _pointer, x, y: self._details.point((x, y)))
        pointer.connect("leave", lambda _pointer: self._details.point(None))
        self.set_child(self._room)
        self.add_overlay(self._picture)
        self.add_overlay(self._details)
        self.add_controller(pointer)

    def fill(self, screen: dict) -> None:
        """Changes what is there, as new widgets would flicker and not know where the pointer is."""
        self._room.set_size_request(*screen["size"])
        self._picture.set_paintable(screen["picture"])
        self._picture.set_alternative_text(screen["text"])
        self._details.fill(screen["tips"], screen["picture"].get_width() / screen["size"][0])


class StatsWindow(Gtk.ApplicationWindow):
    """Follows the figures while it is open. The program ends when it closes, and the watching with it."""

    def __init__(self, app: Gtk.Application, draw: list[str]) -> None:
        super().__init__(application=app, title="Natterpad stats", resizable=False)
        self._draw = draw
        self._scale = 0.0
        self._room: list[float] = []  # what the newest picture was asked to fit
        self._view: StatsView | None = None
        self._file = ""  # unknown until the first picture is there
        self._seen: list = []
        self._drawing = False
        keys = Gtk.ShortcutController()
        keys.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string("Escape"),
                                           Gtk.NamedAction.new("window.close")))
        self.add_controller(keys)
        self.realize()
        for change in ("notify::scale", "notify::scale-factor"):  # only newer versions of GTK have the first
            self.get_surface().connect(change, lambda surface, _: self._follow(_scale(surface)))
        GLib.timeout_add(_CHECK_MS, self._check)

    def open(self) -> None:
        """With the newest figures."""
        self._show_figures(self._scale or max(map(_scale, _monitors())))
        self.present()

    def _follow(self, scale: float) -> None:
        """Keep the picture sharp on the screen that the window is on."""
        if scale != self._scale:
            self._show_figures(scale)

    def _show_figures(self, scale: float) -> None:
        areas = [monitor.get_geometry() for monitor in _monitors()]
        self._scale = scale
        self._room = [scale, min(area.width for area in areas), min(area.height for area in areas) - _BARS]
        screen = _drawn(self._draw, self._room)
        if screen:
            self._view = self._view or StatsView()
            self._view.fill(screen)
            self.set_child(self._view)
            self._file, self._seen = screen["file"], screen["state"]
        elif not self._view:
            self.set_child(Gtk.Label(label="The stats could not be drawn. To see them, run natterpad stats in a "
                                     "terminal.", margin_top=40, margin_bottom=40, margin_start=40, margin_end=40))

    def _check(self) -> bool:
        """Has new figures drawn on another thread, as the window would not respond meanwhile."""
        if self._file and not self._drawing and (state := _saved_state(self._file)) != self._seen:
            self._seen = state
            self._drawing = True
            threading.Thread(target=self._draw_again, args=(self._room,), daemon=True).start()
        return GLib.SOURCE_CONTINUE

    def _draw_again(self, room: list[float]) -> None:
        GLib.idle_add(self._finish, room, _drawn(self._draw, room))

    def _finish(self, room: list[float], screen: dict | None) -> None:
        self._drawing = False
        if screen and room is self._room:  # otherwise a newer picture was shown meanwhile
            self._view.fill(screen)


def _drawn(draw: list[str], room: list[float]) -> dict | None:
    """What stats_picture.py prints, with its pictures ready to show. Works on any thread."""
    try:
        printed = subprocess.run([*draw, *map(str, room)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 timeout=30, check=True).stdout
        screen = json.loads(printed)
        return {**screen, "picture": _texture(screen["picture"]),
                "tips": [(area, corner, _texture(picture)) for area, corner, picture in screen["tips"]]}
    except (OSError, ValueError, subprocess.SubprocessError, GLib.Error) as err:
        print(f"the stats could not be drawn: {type(err).__name__}", file=sys.stderr)  # in the journal
        return None


def _saved_state(path: str) -> list:
    """The same as in desktop/stats_watch.py, which can't be imported here."""
    today = date.today().isoformat()
    try:
        file = os.stat(path)
    except OSError:
        return [today]
    return [today, file.st_ino, file.st_mtime_ns, file.st_size]


def _texture(picture: str) -> Gdk.Texture:
    return Gdk.Texture.new_from_bytes(GLib.Bytes.new(base64.b64decode(picture)))


def _monitors() -> list[Gdk.Monitor]:
    return list(Gdk.Display.get_default().get_monitors())


def _scale(shown_on: Gdk.Monitor | Gdk.Surface) -> float:
    """Older versions of GTK know only whole numbers."""
    return shown_on.get_scale() if hasattr(shown_on, "get_scale") else shown_on.get_scale_factor()


def _activate(app: Gtk.Application) -> None:
    window = app.get_active_window() or StatsWindow(app, sys.argv[2:])
    window.open()


if __name__ == "__main__":
    application = Gtk.Application(application_id=sys.argv[1], flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
    application.connect("startup", lambda _app: Gtk.Settings.get_default().set_property(
        "gtk-application-prefer-dark-theme", True))
    application.connect("activate", _activate)
    application.run()
