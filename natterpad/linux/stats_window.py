"""The stats, in a window of their own. Run as a script by the system Python, which has GTK.

It is given the id that the desktop knows it by, and the command that draws them, see stats_picture.py. There is one
window at a time: running this again brings it to the front with the newest figures.
"""
import base64
import json
import subprocess
import sys

import gi

gi.require_version("Gdk", "4.0")
gi.require_version("Graphene", "1.0")
gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gio, GLib, Graphene, Gtk  # noqa: E402

_BARS = 100  # points, more than the title bar and the desktop's own bars need


class Details(Gtk.Widget):
    """Lies over the picture, and shows the details of whatever the pointer is over."""

    def __init__(self, tips: list, scale: float) -> None:
        """scale is how many pixels of the picture there are to a point."""
        super().__init__(can_target=False)
        self._tips = [(area, corner, _texture(picture)) for area, corner, picture in tips]
        self._scale = scale
        self._shown: tuple | None = None

    def follow(self, x: float, y: float) -> None:
        x, y = x * self._scale, y * self._scale
        self._show(next((tip for tip in self._tips if tip[0][0] <= x < tip[0][2] and tip[0][1] <= y < tip[0][3]),
                        None))

    def leave(self) -> None:
        self._show(None)

    def _show(self, tip: tuple | None) -> None:
        if tip is not self._shown:
            self._shown = tip
            self.queue_draw()

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:
        if self._shown:
            _, corner, picture = self._shown
            place = (*corner, picture.get_width(), picture.get_height())
            snapshot.append_texture(picture, Graphene.Rect().init(*(pixels / self._scale for pixels in place)))


class StatsWindow(Gtk.ApplicationWindow):
    def __init__(self, app: Gtk.Application, draw: list[str]) -> None:
        super().__init__(application=app, title="Natterpad stats", resizable=False)
        self._draw = draw
        self._scale = 0.0
        keys = Gtk.ShortcutController()
        keys.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string("Escape"),
                                           Gtk.NamedAction.new("window.close")))
        self.add_controller(keys)
        self.realize()
        for change in ("notify::scale", "notify::scale-factor"):  # only newer versions of GTK have the first
            self.get_surface().connect(change, lambda surface, _: self._follow(_scale(surface)))

    def open(self) -> None:
        """With the newest figures."""
        self._show_figures(self._scale or max(map(_scale, _monitors())))
        self.present()

    def _follow(self, scale: float) -> None:
        """Keep the picture sharp on the screen that the window is on."""
        if scale != self._scale:
            self._show_figures(scale)

    def _show_figures(self, scale: float) -> None:
        self._scale = scale
        try:
            self.set_child(self._picture(scale))
        except (OSError, ValueError, subprocess.SubprocessError, GLib.Error) as err:
            print(f"the stats could not be drawn: {type(err).__name__}", file=sys.stderr)  # in the journal
            self.set_child(Gtk.Label(label="The stats could not be drawn. To see them, run natterpad stats in a "
                                     "terminal.", margin_top=40, margin_bottom=40, margin_start=40, margin_end=40))

    def _picture(self, scale: float) -> Gtk.Overlay:
        areas = [monitor.get_geometry() for monitor in _monitors()]
        width, height = min(area.width for area in areas), min(area.height for area in areas) - _BARS
        drawn = subprocess.run([*self._draw, str(scale), str(width), str(height)], stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, timeout=30, check=True).stdout
        screen = json.loads(drawn)
        image = _texture(screen["picture"])
        picture = Gtk.Picture.new_for_paintable(image)
        picture.set_alternative_text(screen["text"])
        room = Gtk.Box()  # the picture itself would ask for as many points as it has pixels
        room.set_size_request(*screen["size"])
        details = Details(screen["tips"], image.get_width() / screen["size"][0])
        pointer = Gtk.EventControllerMotion()
        for event in ("enter", "motion"):
            pointer.connect(event, lambda _pointer, x, y: details.follow(x, y))
        pointer.connect("leave", lambda _pointer: details.leave())
        overlay = Gtk.Overlay(child=room)
        overlay.add_overlay(picture)
        overlay.add_overlay(details)
        overlay.add_controller(pointer)
        return overlay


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
