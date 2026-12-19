"""Draws the pop-up. Run as a script by the system Python, which has GTK.

Each line of input is a JSON object: {"runs": [[text, corrected], ...], "seconds": 1.5} shows
the window, and {} hides it. The words are only ever in memory. GTK uses X11 here, because only
there can a window stay out of the way of the keyboard focus on every desktop.
"""
import ctypes
import json
import os
import sys

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("GdkX11", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GdkX11, GLib, Gtk  # noqa: E402, F401  (GdkX11 adds get_xid)

_CSS = b"""
window { background: transparent; }
.panel { background: #12343b; border-radius: 16px; padding: 16px; }
.key { background: #ffc145; color: #12343b; border-radius: 9px; padding: 8px; }
.words { color: #edf5f7; font-size: 14pt; }
"""
_CORRECTED = '<span background="#ffc145" foreground="#12343b">{}</span>'
_LISTENING = '<span foreground="#8ba3a7">Listening…</span>'
_WIDTH, _GAP, _MARGIN = 680, 16, 56
_INPUT_SHAPE = 2


def markup(runs: list) -> str:
    pieces = ((GLib.markup_escape_text(text), corrected) for text, corrected in runs)
    return "".join(_CORRECTED.format(text) if corrected else text for text, corrected in pieces) or _LISTENING


def let_clicks_through(xid: int) -> None:
    """Give the window an empty input area. PyGObject offers this only with an extra package."""
    x11, fixes = ctypes.CDLL("libX11.so.6"), ctypes.CDLL("libXfixes.so.3")
    x11.XOpenDisplay.restype = ctypes.c_void_p
    fixes.XFixesCreateRegion.restype = ctypes.c_ulong
    display = ctypes.c_void_p(x11.XOpenDisplay(None))
    nothing = ctypes.c_ulong(fixes.XFixesCreateRegion(display, None, 0))
    fixes.XFixesSetWindowShapeRegion(display, ctypes.c_ulong(xid), _INPUT_SHAPE, 0, 0, nothing)
    x11.XCloseDisplay(display)


class Panel:
    """The window on one screen."""

    def __init__(self) -> None:
        self._window = Gtk.Window(type=Gtk.WindowType.POPUP)  # the window manager never focuses these
        self._window.set_accept_focus(False)
        screen = self._window.get_screen()
        if visual := screen.get_rgba_visual():
            self._window.set_visual(visual)  # for the rounded corners
        self._label = Gtk.Label(xalign=0, wrap=True, hexpand=True)
        self._window.add(self._contents())
        self._window.realize()
        let_clicks_through(self._window.get_window().get_xid())

    def _contents(self) -> Gtk.Box:
        panel = Gtk.Box(spacing=_GAP)
        key = Gtk.Image.new_from_icon_name("audio-input-microphone-symbolic", Gtk.IconSize.LARGE_TOOLBAR)
        key.set_valign(Gtk.Align.START)
        for widget, name in ((panel, "panel"), (key, "key"), (self._label, "words")):
            widget.get_style_context().add_class(name)
        panel.pack_start(key, False, False, 0)
        panel.pack_start(self._label, True, True, 0)
        panel.set_size_request(_WIDTH, -1)
        panel.show_all()
        return panel

    def show(self, words: str, area: Gdk.Rectangle) -> None:
        self._label.set_markup(words)
        height = self._window.get_child().get_preferred_height_for_width(_WIDTH).natural_height
        self._window.resize(_WIDTH, height)
        self._window.move(area.x + (area.width - _WIDTH) // 2, area.y + area.height - height - _MARGIN)
        self._window.show()

    def hide(self) -> None:
        self._window.hide()


class Screens:
    """Shows the same on every screen, because Wayland won't say which one is in use."""

    def __init__(self) -> None:
        self._timer = 0
        self._panels: list[Panel] = []
        styles = Gtk.CssProvider()
        styles.load_from_data(_CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), styles,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def show(self, runs: list, seconds: float) -> None:
        self._stop_timer()
        display = Gdk.Display.get_default()
        areas = [display.get_monitor(index).get_workarea() for index in range(display.get_n_monitors())]
        self._panels += [Panel() for _ in areas[len(self._panels):]]
        for panel in self._panels[len(areas):]:  # a screen was unplugged
            panel.hide()
        words = markup(runs)
        for panel, area in zip(self._panels, areas):
            panel.show(words, area)
        if seconds:
            self._timer = GLib.timeout_add(int(seconds * 1000), self._expire)

    def hide(self) -> None:
        self._stop_timer()
        for panel in self._panels:
            panel.hide()

    def _expire(self) -> bool:
        self._timer = 0
        self.hide()
        return GLib.SOURCE_REMOVE

    def _stop_timer(self) -> None:
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0


class Requests:
    """Reads the input as it arrives. Several lines may come at once, and only the last still matters."""

    def __init__(self, screens: Screens) -> None:
        self._screens = screens
        self._partial = b""
        GLib.io_add_watch(GLib.IOChannel.unix_new(sys.stdin.fileno()), GLib.PRIORITY_DEFAULT,
                          GLib.IOCondition.IN | GLib.IOCondition.HUP, self._read)

    def _read(self, _channel: GLib.IOChannel, _condition: GLib.IOCondition) -> bool:
        try:
            return self._obey(os.read(sys.stdin.fileno(), 65536))
        except Exception:  # end, so that nothing stays on the screen and a fresh one is started
            Gtk.main_quit()
            return GLib.SOURCE_REMOVE

    def _obey(self, data: bytes) -> bool:
        if not data:  # Natterpad has ended
            Gtk.main_quit()
            return GLib.SOURCE_REMOVE
        *lines, self._partial = (self._partial + data).split(b"\n")
        if lines:
            request = json.loads(lines[-1])
            if request:
                self._screens.show(request["runs"], request["seconds"])
            else:
                self._screens.hide()
        return GLib.SOURCE_CONTINUE


if __name__ == "__main__":
    if not Gtk.init_check()[0]:
        sys.exit("no X11 display")
    requests = Requests(Screens())
    print("ready", flush=True)
    Gtk.main()
