"""Watches whether anything but the talk key is used, for shortcut_portal.py. Run by the system Python.

GNOME tells once when the user is next active, so it is asked again each time. That costs nothing while nothing is used,
and ends with the first other key or movement of the mouse.
"""
import time
from collections.abc import Callable

from gi.repository import Gio, GLib

from talk_key_tally import CLOSE, Tally

_NAME, _PATH = "org.gnome.Mutter.IdleMonitor", "/org/gnome/Mutter/IdleMonitor/Core"
_CALL_MS = 1000
_SETTLE_MS = 15  # our own last key may count as activity this much later
_LOOK_MS = 50
_LATE = 0.03  # GNOME usually answers within a few milliseconds
_HELD_UP = 0.08  # our own question is often a little late on a busy computer, which does no harm


class ActivityWatch:
    """While GNOME or this program is held up, several keys can look like one. So GNOME is also asked often, and the
    watch ends if its answer or our question is late. A shorter hold-up can only hide keys that were used within about
    a tenth of a second.
    """

    def __init__(self, bus: Gio.DBusConnection) -> None:
        self._bus = bus
        self._tally: Tally | None = None  # None unless everything since the start is known
        self._number = 0  # of the watch that GNOME tells about next
        self._looked = 0.0  # when GNOME was last asked
        bus.signal_subscribe(_NAME, _NAME, "WatchFired", _PATH, None, Gio.DBusSignalFlags.NONE,
                             lambda *news: self._fired(news[5].unpack()[0]))

    def start(self, seconds: float) -> None:
        """An earlier watch needs no end, as GNOME drops it once it has told."""
        self._number = 0
        self._tally = tally = Tally(time.monotonic() + _SETTLE_MS / 1000)
        GLib.timeout_add(_SETTLE_MS, self._begin, tally)
        GLib.timeout_add(int(seconds * 1000), self._end, tally)

    def stop(self) -> None:
        self._tally = None

    def key_signal(self, milliseconds: int) -> None:
        """The portal has told about the talk key."""
        if self._tally:
            self._tally.signal(milliseconds / 1000)

    def ask(self, on_answer: Callable[[float | None], None]) -> None:
        """When anything else was last used, or None if that isn't certain. Always answers, a moment later."""
        tally = self._tally

        def judge(idle: int | None) -> None:
            certain = tally is not None and tally is self._tally and idle is not None
            on_answer(tally.last_other(time.monotonic() - idle / 1000) if certain else None)

        def look() -> bool:
            self._call("GetIdletime", judge)
            return GLib.SOURCE_REMOVE

        if tally:
            GLib.timeout_add(int(CLOSE * 1000), look)  # as the signal for the last activity may be on its way
        else:
            on_answer(None)

    def _begin(self, tally: Tally) -> bool:
        if tally is self._tally:
            self._watch_on(tally, first=True)
        return GLib.SOURCE_REMOVE

    def _watch_on(self, tally: Tally, first: bool = False) -> None:
        def placed(number: int | None) -> None:
            if not self._goes_on(tally, number):
                return
            self._number = number
            if first:
                tally.place(time.monotonic())
                self._call("GetIdletime", started)

        def started(idle: int | None) -> None:
            if self._goes_on(tally, idle):
                self._looked = time.monotonic()
                tally.start_from(self._looked - idle / 1000)
                GLib.timeout_add(_LOOK_MS, self._look, tally)

        self._call("AddUserActiveWatch", placed)

    def _fired(self, number: int) -> None:
        if (tally := self._tally) and number == self._number:
            tally.activity(time.monotonic())
            if self._goes_on(tally, number):
                self._watch_on(tally)

    def _look(self, tally: Tally) -> bool:
        now = time.monotonic()
        if now - self._looked > _LOOK_MS / 1000 + _HELD_UP:
            self._end(tally)
        if tally is self._tally:
            self._looked = now
            self._call("GetIdletime", lambda idle: self._goes_on(tally, idle))
        return tally is self._tally

    def _goes_on(self, tally: Tally, answer: int | None) -> bool:
        """False if this watch is over, which it also is without an answer."""
        if answer is None or tally.broken:
            self._end(tally)
        return tally is self._tally

    def _end(self, tally: Tally) -> bool:
        if tally is self._tally:
            self._tally = None
        return GLib.SOURCE_REMOVE

    def _call(self, method: str, on_answer: Callable[[int | None], None]) -> None:
        """The answer is None if it came late or not at all."""
        asked = time.monotonic()

        def answered(bus: Gio.DBusConnection, result: Gio.AsyncResult) -> None:
            try:
                answer = bus.call_finish(result).unpack()[0]
            except GLib.Error:
                answer = None
            on_answer(answer if time.monotonic() - asked <= _LATE else None)

        self._bus.call(_NAME, _PATH, _NAME, method, None, None, Gio.DBusCallFlags.NONE, _CALL_MS, None, answered)
