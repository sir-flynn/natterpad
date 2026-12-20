"""Draws the pop-up. Run as a script by the system Python, which has GTK.

Each line of input is a JSON object: {"cards": [[[text, corrected, shown], ...], ...], "seconds": 1.5,
"listening": true, "battery": [percent, charging], "hop": false} shows the window, and {} hides it.
{"level": 3} says how loud the voice is, from 0 to 5.
The words are only ever in memory.

GTK uses X11 here, because only there can a window stay out of the way of the keyboard focus on
every desktop.
"""
import ctypes
import json
import math
import os
import sys
from collections.abc import Callable

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("GdkX11", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GdkX11, Gio, GLib, Gtk  # noqa: E402, F401  (GdkX11 adds get_xid)

# The colours are those of natterpad/palette.py, which the system Python can't import.
_CSS = b"""
window { background: transparent; }
.panel { background: #222a12; border: 2px solid #5b6f24; border-radius: 26px; margin: 4px 0 4px 8px; }
.see-through .panel { background: rgba(34, 42, 18, 0.8); }
.waiting .panel { background: #5b6f24; border-color: #222a12; }
.words { color: #f7efd0; font-size: 14pt; padding: 14px 22px 14px 72px; }
.throat { background: #f7efd0; color: #222a12; border: 5px solid #5b6f24; border-radius: 32px;
          transition: box-shadow 120ms ease-out; }
.waiting .throat { border-color: #222a12; }
.hearing .throat { border-color: #f2dc3c; }
.battery { border: 1px solid #222a12; border-radius: 4px; padding: 2px; }
.battery.low { border-color: #c62828; }
.tip { background: #222a12; border-radius: 0 1px 1px 0; }
.level { background: #222a12; border-radius: 1px; }
.level.low { background: #c62828; }
.level.charging { background: #2c7a34; }
""" + b"".join(b".hearing .throat.level-%d { box-shadow: inset 0 0 0 %.1fpx #f2dc3c; }\n" % (level, 1.5 * level)
           for level in range(1, 6))  # the ring swells with the voice
_PLAIN = '<span alpha="{alpha}">{text}</span>'
_CORRECTED = '<span background="#f2dc3c" foreground="{colour}" alpha="{alpha}" background_alpha="{back}">{text}</span>'
_CREAM, _POND = (0xf7, 0xef, 0xd0), (0x22, 0x2a, 0x12)
_OPAQUE = 65535
_LISTENING = '<span foreground="#b4bd85">Listening…</span>'
_LOW_PERCENT = 10
_BATTERY_WIDTH, _LEAST_FILL = 19, 4
_WIDTH, _BETWEEN, _MARGIN = 656, 4, 56
_THROAT, _MICROPHONE = 64, 20
_EXTENSION = "io.github.sir_flynn.Natterpad"
_ANSWER_MS = 200
_INPUT_SHAPE = 2
_ARRIVE_MS, _GLOW_MS, _FRAME_MS, _RISE = 160, 250, 16, 14
_HOP_MS, _HOP = 1100, 36


def alpha(amount: float) -> int:
    return max(1, round(amount * _OPAQUE))  # 0 would mean opaque


def markup(runs: list, glow: float) -> str:
    """Each run is its text, whether it was corrected, and how much of it shows, from 0 to 1.

    The glow, also from 0 to 1, is how far the marks on corrected words have come up.
    """
    colour = "#" + "".join(f"{round(a + (b - a) * glow):02x}" for a, b in zip(_CREAM, _POND))
    return "".join(
        (_CORRECTED if corrected else _PLAIN).format(text=GLib.markup_escape_text(text), colour=colour,
                                                     alpha=alpha(shown), back=alpha(shown * glow))
        for text, corrected, shown in runs) or _LISTENING


class Motion:
    """Calls a step with how far it has got, from 0 to 1. Only the newest run counts."""

    def __init__(self, milliseconds: int, step: Callable[[float], None]) -> None:
        self._microseconds, self._step = milliseconds * 1000, step
        self._timer = 0

    def start(self) -> None:
        self.stop()
        if not Gtk.Settings.get_default().get_property("gtk-enable-animations"):
            self._step(1.0)
            return
        self._started = GLib.get_monotonic_time()
        self._step(0.0)
        self._timer = GLib.timeout_add(_FRAME_MS, self._advance)

    def stop(self) -> None:
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0

    def _advance(self) -> bool:
        progress = min(1.0, (GLib.get_monotonic_time() - self._started) / self._microseconds)
        self._step(1 - (1 - progress) ** 3)  # fast at first, then gently to a stop
        if progress < 1:
            return GLib.SOURCE_CONTINUE
        self._timer = 0
        return GLib.SOURCE_REMOVE


def let_clicks_through(xid: int) -> None:
    """Give the window an empty input area. PyGObject offers this only with an extra package."""
    x11, fixes = ctypes.CDLL("libX11.so.6"), ctypes.CDLL("libXfixes.so.3")
    x11.XOpenDisplay.restype = ctypes.c_void_p
    fixes.XFixesCreateRegion.restype = ctypes.c_ulong
    display = ctypes.c_void_p(x11.XOpenDisplay(None))
    nothing = ctypes.c_ulong(fixes.XFixesCreateRegion(display, None, 0))
    fixes.XFixesSetWindowShapeRegion(display, ctypes.c_ulong(xid), _INPUT_SHAPE, 0, 0, nothing)
    x11.XCloseDisplay(display)


def add_class(widget: Gtk.Widget, name: str, wanted: bool = True) -> None:
    style = widget.get_style_context()
    (style.add_class if wanted else style.remove_class)(name)


class Card(Gtk.Overlay):
    """One phrase, beside the toad's throat, which has a yellow edge while it listens."""

    def __init__(self) -> None:
        super().__init__()
        self.set_size_request(_WIDTH, _THROAT)  # without a width, the window grows with every change
        self._runs: list = []
        self._glow = 1.0
        self._glowing = Motion(_GLOW_MS, self._set_glow)
        panel = Gtk.Box()
        self._words = Gtk.Label(xalign=0, wrap=True, hexpand=True)
        panel.add(self._words)
        self._throat = Throat()
        self.add(panel)
        self.add_overlay(self._throat)
        add_class(panel, "panel")
        add_class(self._words, "words")
        self.show_all()

    def show_phrase(self, runs: list, battery: list | None, newest: bool, listening: bool) -> None:
        was_corrected = any(corrected for _, corrected, _ in self._runs)
        self._runs = runs
        if not was_corrected and any(corrected for _, corrected, _ in runs):
            self._glowing.start()
        else:
            self._set_glow(self._glow)
        add_class(self, "see-through", not listening)
        add_class(self, "waiting", listening and not newest)
        add_class(self, "hearing", listening and newest)
        self._throat.battery.set_level(battery)

    def clear(self) -> None:
        """Hide it, and don't keep its words in memory."""
        self.hide()
        self._glowing.stop()
        self._runs = []
        self._words.set_text("")

    def hear(self, level: int) -> None:
        self._throat.hear(level)

    def _set_glow(self, glow: float) -> None:
        self._glow = glow
        self._words.set_markup(markup(self._runs, glow))


class Throat(Gtk.Box):
    """Holds the microphone and the battery. Round beside one line, and stretched beside more."""

    def __init__(self) -> None:
        super().__init__(halign=Gtk.Align.START)
        self.set_size_request(_THROAT, _THROAT)
        microphone = Gtk.Image.new_from_icon_name("audio-input-microphone-symbolic", Gtk.IconSize.BUTTON)
        microphone.set_pixel_size(_MICROPHONE)
        self.battery = BatteryIcon()
        contents = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, valign=Gtk.Align.CENTER, hexpand=True)
        contents.add(microphone)
        contents.add(self.battery)
        self.add(contents)
        add_class(self, "throat")
        self._level = 0

    def hear(self, level: int) -> None:
        add_class(self, f"level-{self._level}", False)
        add_class(self, f"level-{level}")
        self._level = level


class BatteryIcon(Gtk.Box):
    """An outline filled as far as the battery is. Red when nearly empty, green while charging."""

    def __init__(self) -> None:
        super().__init__(halign=Gtk.Align.CENTER, spacing=1)
        self._fill = Gtk.Box(halign=Gtk.Align.START)
        self._case = case = Gtk.Box()
        case.set_size_request(_BATTERY_WIDTH + 6, 14)  # with the border and a gap inside it
        case.pack_start(self._fill, False, False, 0)
        tip = Gtk.Box(valign=Gtk.Align.CENTER)
        tip.set_size_request(2, 5)
        self.add(case)
        self.add(tip)
        for widget, name in ((case, "battery"), (tip, "tip"), (self._fill, "level")):
            add_class(widget, name)

    def set_level(self, level: list | None) -> None:
        self.set_visible(level is not None)
        if level is None:
            return
        percent, charging = level
        self._fill.set_size_request(max(_LEAST_FILL, round(_BATTERY_WIDTH * percent / 100)), -1)
        add_class(self._fill, "charging", charging)
        for widget in (self._case, self._fill):
            add_class(widget, "low", percent <= _LOW_PERCENT and not charging)


class Stack:
    """The window on one screen. The newest phrase is at the top, and the battery is on the oldest."""

    def __init__(self) -> None:
        self._window = Gtk.Window(type=Gtk.WindowType.POPUP)  # the window manager never focuses these
        self._window.set_accept_focus(False)
        if visual := self._window.get_screen().get_rgba_visual():
            self._window.set_visual(visual)  # for the rounded corners
        self._box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=_BETWEEN, visible=True)
        self._window.add(self._box)
        self._cards: list[Card] = []  # from the bottom up
        self._place = 0, 0
        self._arriving = Motion(_ARRIVE_MS, self._arrive)
        self._arrived = 1.0
        self._hopping = Motion(_HOP_MS, self._leap)
        self._height = 0.0  # above its place, while it hops
        self._window.realize()
        let_clicks_through(self._window.get_window().get_xid())

    def show(self, phrases: list, battery: list | None, listening: bool, hop: bool, area: Gdk.Rectangle) -> None:
        while len(self._cards) < len(phrases):
            self._cards.append(Card())
            self._box.pack_end(self._cards[-1], False, False, 0)
        for card in self._cards[len(phrases):]:
            card.clear()
        for index, (card, runs) in enumerate(zip(self._cards, phrases)):
            newest = index == len(phrases) - 1
            card.show_phrase(runs, None if index else battery, newest, listening)
            card.show()
        height = self._box.get_preferred_height_for_width(_WIDTH).natural_height
        self._window.resize(_WIDTH, height)
        self._place = area.x + (area.width - _WIDTH) // 2, area.y + area.height - height - _MARGIN
        if self._window.get_visible():
            self._window.get_window().move_resize(*self._corner(), _WIDTH, height)  # GTK would do one, then the other
            self._arrive(self._arrived)
        else:
            self._arriving.start()
            self._window.show()
        self._land()
        if hop:
            self._hopping.start()

    def hear(self, level: int) -> None:
        for card in self._cards:
            card.hear(level)

    def hide(self) -> None:
        self._arriving.stop()
        self._land()
        self._window.hide()
        for card in self._cards:
            card.clear()

    def _land(self) -> None:
        self._hopping.stop()
        if self._height:
            self._leap(1.0)

    def _leap(self, progress: float) -> None:
        """Two hops, the second one smaller."""
        self._height = _HOP * (1 - progress) * abs(math.sin(2 * math.pi * progress))
        self._arrive(self._arrived)

    def _arrive(self, progress: float) -> None:
        self._arrived = progress
        self._window.move(*self._corner())
        Gtk.Widget.set_opacity(self._window, progress)  # the one for windows is deprecated

    def _corner(self) -> tuple[int, int]:
        """Where its top left is now, on its way in or in a hop."""
        x, y = self._place
        return x, y + round(_RISE * (1 - self._arrived) - self._height)


def screen_in_use() -> str:
    """The name of the screen with the focused window, such as DP-1, if our GNOME extension is there to say."""
    try:
        reply = Gio.bus_get_sync(Gio.BusType.SESSION).call_sync(
            _EXTENSION, "/" + _EXTENSION.replace(".", "/"), _EXTENSION, "FocusedMonitor", None,
            GLib.VariantType("(s)"), Gio.DBusCallFlags.NO_AUTO_START, _ANSWER_MS)
        return reply.unpack()[0]
    except GLib.Error:
        return ""


class Screens:
    """Shows the pop-up on the screen in use, or on all of them if that isn't known."""

    def __init__(self) -> None:
        self._timer = 0
        self._stacks: dict[int, Stack] = {}
        styles = Gtk.CssProvider()
        styles.load_from_data(_CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), styles,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def show(self, phrases: list, listening: bool, seconds: float, battery: list | None, hop: bool) -> None:
        self._stop_timer()
        display = Gdk.Display.get_default()
        screens = {index: display.get_monitor(index) for index in range(display.get_n_monitors())}
        name = screen_in_use() if len(screens) > 1 else ""
        chosen = {index: screen for index, screen in screens.items() if screen.get_model() == name} or screens
        for index in self._stacks.keys() - chosen.keys():
            self._stacks[index].hide()
        for index, screen in chosen.items():
            if index not in self._stacks:
                self._stacks[index] = Stack()
            self._stacks[index].show(phrases, battery, listening, hop, screen.get_workarea())
        if seconds:
            self._timer = GLib.timeout_add(int(seconds * 1000), self._expire)

    def hear(self, level: int) -> None:
        for stack in self._stacks.values():
            stack.hear(level)

    def hide(self) -> None:
        self._stop_timer()
        for stack in self._stacks.values():
            stack.hide()

    def _expire(self) -> bool:
        self._timer = 0
        self.hide()
        return GLib.SOURCE_REMOVE

    def _stop_timer(self) -> None:
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0


class Requests:
    """Reads the input as it arrives. Several lines may come at once, and only the last of each kind still matters."""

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
        requests = [json.loads(line) for line in lines]
        views = [request for request in requests if "level" not in request]
        levels = [request["level"] for request in requests if "level" in request]
        if views:
            request = views[-1]
            if request:
                self._screens.show(request["cards"], request["listening"], request["seconds"], request["battery"],
                                   request["hop"])
            else:
                self._screens.hide()
        if levels:
            self._screens.hear(levels[-1])
        return GLib.SOURCE_CONTINUE


if __name__ == "__main__":
    if not Gtk.init_check()[0]:
        sys.exit("no X11 display")
    requests = Requests(Screens())
    print("ready", flush=True)
    Gtk.main()
