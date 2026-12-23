"""The stats and the settings, in a window. Run as a script by the system Python, which has GTK.

It is given the id that the desktop knows it by, the page to open, and the command that draws pages, see
stats_picture.py. There is one window at a time: running this again brings it to the front. While it is open, it follows
the figures.
"""
import base64
import json
import os
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from datetime import date

import gi

gi.require_version("Gdk", "4.0")
gi.require_version("Graphene", "1.0")
gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gio, GLib, Graphene, Gtk  # noqa: E402

_BARS = 100  # points, more than the title bar and the desktop's own bars need
_CHECK_MS = 250
_PAUSE = 0.5  # seconds between drawings, as each one keeps a processor busy while somebody talks
_DIGITS, _FIELD = 3, (76, 32)  # of a number that is typed, and the size of the field for it in points
_PAGES = ("stats", "mind", "settings", "question", "names")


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
    """The picture, its text for screen readers, and the details. on_click is given an action of the page."""

    def __init__(self, on_click: Callable[[list[str]], None]) -> None:
        super().__init__()
        self._on_click = on_click
        self._clicks: list = []
        self._scale = 1.0
        self._field: Gtk.Entry | None = None  # while a number is being typed
        self._room = Gtk.Box()  # the picture itself would ask for as many points as it has pixels
        self._picture = Gtk.Picture()
        self._details = Details()
        pointer = Gtk.EventControllerMotion()
        for event in ("enter", "motion"):
            pointer.connect(event, lambda _pointer, x, y: self._follow(x, y))
        pointer.connect("leave", lambda _pointer: self._details.point(None))
        press = Gtk.GestureClick()
        press.connect("pressed", lambda _press, count, x, y: self._click(x, y, count))
        self.set_child(self._room)
        self.add_overlay(self._picture)
        self.add_overlay(self._details)
        self.add_controller(pointer)
        self.add_controller(press)

    def _follow(self, x: float, y: float) -> None:
        self._details.point((x, y))
        self.set_cursor_from_name("pointer" if self._find(x, y) else None)

    def _click(self, x: float, y: float, count: int) -> None:
        """The second half of a double click must not open something twice, but it can count twice."""
        action = self._find(x, y)
        self._answer(save=True)
        if action and action[0] == "ask":
            self._ask(action[1])
        elif action and (count == 1 or action[0] == "typing"):
            self._on_click(action)

    def _ask(self, what: str) -> None:
        """A field over the number. Enter or a click elsewhere saves what is typed there, and Escape doesn't."""
        area = next(area for area, action in self._clicks if action == ["ask", what])
        left, top = ((area[side] + area[side + 2]) / 2 / self._scale - _FIELD[side] / 2 for side in (0, 1))
        self._field = Gtk.Entry(name=what, max_length=_DIGITS, max_width_chars=_DIGITS, xalign=0.5,
                                input_purpose=Gtk.InputPurpose.DIGITS, halign=Gtk.Align.START, valign=Gtk.Align.START,
                                margin_start=round(left), margin_top=round(top))
        self._field.set_size_request(*_FIELD)
        self._field.connect("activate", lambda _field: self._answer(save=True))
        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", lambda _keys, key, *_: key == Gdk.KEY_Escape and self._answer(save=False))
        self._field.add_controller(keys)
        self.add_overlay(self._field)
        self._field.grab_focus()

    def _answer(self, save: bool) -> bool:
        """Takes the field away again. True, so that Escape doesn't close the window as well."""
        if field := self._field:
            self._field = None
            self.remove_overlay(field)
            if save and field.get_text():
                self._on_click([field.get_name(), field.get_text()])
        return True

    def _find(self, x: float, y: float) -> list[str] | None:
        x, y = x * self._scale, y * self._scale
        return next((action for (left, top, right, bottom), action in self._clicks
                     if left <= x < right and top <= y < bottom), None)

    def fill(self, screen: dict) -> None:
        """Changes what is there, as new widgets would flicker and not know where the pointer is."""
        self._room.set_size_request(*screen["size"])
        self._picture.set_paintable(screen["picture"])
        self._picture.set_alternative_text(screen["text"])
        self._scale = screen["picture"].get_width() / screen["size"][0]
        self._clicks = screen["clicks"]
        self._details.fill(screen["tips"], self._scale)


class StatsWindow(Gtk.ApplicationWindow):
    """Follows the figures while it is open. The program ends when it closes, and the watching with it."""

    def __init__(self, app: Gtk.Application, draw: list[str]) -> None:
        super().__init__(application=app, title="Natterpad", resizable=False)
        self._draw = draw
        self._scale = 0.0
        self._room: list[float] = []  # what the newest picture was asked to fit
        self._view: StatsView | None = None
        self._page = "stats"
        self._drawn_page = ""  # the last one that was drawn, or that could not be
        self._files: list[str] = []  # unknown until the first picture is there
        self._clicked: list[list[str]] = []  # what still has to be done
        self._seen: list = []
        self._drawing = False
        self._drawn_at = 0.0
        keys = Gtk.ShortcutController()
        keys.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string("Escape"),
                                           Gtk.NamedAction.new("window.close")))
        self.add_controller(keys)
        self.realize()
        for change in ("notify::scale", "notify::scale-factor"):  # only newer versions of GTK have the first
            self.get_surface().connect(change, lambda surface, _: self._follow(_scale(surface)))
        GLib.timeout_add(_CHECK_MS, self._check)

    def open(self, page: str) -> None:
        """With the newest figures."""
        self._page = page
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
        screen = _drawn(self._draw, [*self._room, self._page])
        if screen:
            self._view = self._view or StatsView(self._click)
            self._view.fill(screen)
            self.set_child(self._view)
            self._files, self._seen, self._drawn_page = screen["files"], screen["state"], self._page
        elif not self._view:
            self.set_child(Gtk.Label(label="The stats could not be drawn. To see them, run natterpad stats in a "
                                     "terminal.", margin_top=40, margin_bottom=40, margin_start=40, margin_end=40))

    def _click(self, action: list[str]) -> None:
        if action[0] == "page":
            self._page, self._drawn_page = action[1], ""
        else:
            self._clicked.append(action)
        self._check()

    def _check(self) -> bool:
        """Has new figures drawn on another thread, as the window would not respond meanwhile."""
        if self._files and not self._drawing and (self._clicked or self._page != self._drawn_page
                                                  or self._has_changed()):
            clicked, self._clicked = self._clicked, []
            self._drawing = True
            threading.Thread(target=self._draw_again, args=(self._room, self._page, clicked), daemon=True).start()
        return GLib.SOURCE_CONTINUE

    def _has_changed(self) -> bool:
        return time.monotonic() - self._drawn_at > _PAUSE and _saved_state(self._files) != self._seen

    def _draw_again(self, room: list[float], page: str, clicked: list[list[str]]) -> None:
        state = _saved_state(self._files)
        screen = _drawn(self._draw, [*room, page, *map(json.dumps, clicked)])
        GLib.idle_add(self._finish, room, page, screen, screen["state"] if screen else state)

    def _finish(self, room: list[float], page: str, screen: dict | None, state: list) -> None:
        """An outdated picture changes nothing, so that _check has another one drawn if that is still needed."""
        self._drawing, self._drawn_at = False, time.monotonic()
        if room is not self._room or page != self._page:
            return
        self._seen, self._drawn_page = state, page
        if screen:
            self._files = screen["files"]
            self._view.fill(screen)


def _drawn(draw: list[str], asked: list) -> dict | None:
    """What stats_picture.py prints, with its pictures ready to show. Works on any thread."""
    try:
        printed = subprocess.run([*draw, *map(str, asked)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 timeout=30, check=True).stdout
        screen = json.loads(printed)
        return {**screen, "picture": _texture(screen["picture"]),
                "tips": [(area, corner, _texture(picture)) for area, corner, picture in screen["tips"]]}
    except (OSError, ValueError, subprocess.SubprocessError, GLib.Error) as err:
        print(f"the stats could not be drawn: {type(err).__name__}", file=sys.stderr)  # in the journal
        return None


def _saved_state(paths: list[str]) -> list:
    """The same as in desktop/stats_watch.py, which can't be imported here."""
    return [date.today().isoformat(), *map(_state, paths)]


def _state(path: str) -> list[int]:
    try:
        file = os.stat(path)
    except OSError:
        return []
    return [file.st_ino, file.st_mtime_ns, file.st_size]


def _texture(picture: str) -> Gdk.Texture:
    return Gdk.Texture.new_from_bytes(GLib.Bytes.new(base64.b64decode(picture)))


def _monitors() -> list[Gdk.Monitor]:
    return list(Gdk.Display.get_default().get_monitors())


def _scale(shown_on: Gdk.Monitor | Gdk.Surface) -> float:
    """Older versions of GTK know only whole numbers."""
    return shown_on.get_scale() if hasattr(shown_on, "get_scale") else shown_on.get_scale_factor()


def _open(app: Gtk.Application, line: Gio.ApplicationCommandLine) -> int:
    """Also called when this is run again, with the page that was asked for then."""
    window = app.get_active_window() or StatsWindow(app, sys.argv[3:])
    page = line.get_arguments()[-1]
    window.open(page if page in _PAGES else _PAGES[0])  # other programs can send anything
    return 0


if __name__ == "__main__":
    application = Gtk.Application(application_id=sys.argv[1], flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
    application.connect("startup", lambda _app: Gtk.Settings.get_default().set_property(
        "gtk-application-prefer-dark-theme", True))
    application.connect("command-line", _open)
    application.run([sys.argv[0], sys.argv[2]])
