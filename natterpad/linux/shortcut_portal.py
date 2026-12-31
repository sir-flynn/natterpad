"""Asks the desktop for one shortcut, and says when it is pressed. Run by the system Python, which has D-Bus.

It is given the app's id. Each line of input is a JSON object: {"key": "F9", "ask": true} uses this key, and {}
lets go of it. Without "ask", the desktop may not show its window, so only a key that was agreed to before is used.
It prints {"event": "key", "key": "F9", "name": "F9"} once the key works, with the desktop's own name for it,
{"event": "press"}, {"event": "release"}, and {"event": "closed", "key": "F9", "why": "..."} when it no longer works.
Why is one of:
missing: this desktop has no such portal
unknown: it doesn't know the app
refused: the user didn't agree
unasked: the user would have had to be asked
slow: it hasn't answered, as it is still starting or is asking the user
lost: the desktop has ended it, for example as it is restarting

{"watch": 120} begins to watch for this many seconds whether anything but that key is used, and {"others": 1} asks. The
answer is {"event": "others", "number": 1, "at": 5.2}, or null if it isn't certain. See activity_watch.py.

The portal passes on this shortcut only. No other key is seen here, and no input device is ever opened.
"""
import json
import os
import re
import secrets
import sys
from collections.abc import Callable
from pathlib import Path

from gi.repository import Gio, GLib

sys.path.append(str(Path(__file__).parent))  # which -I leaves out. Last, so that nothing there hides another module
from activity_watch import ActivityWatch  # noqa: E402  (the path must be there first)

_PORTAL, _PATH = "org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop"
_SHORTCUTS = "org.freedesktop.portal.GlobalShortcuts"
_LOGIN = "org.freedesktop.login1"
_DBUS, _DBUS_PATH = "org.freedesktop.DBus", "/org/freedesktop/DBus"
_PROPERTIES = "org.freedesktop.DBus.Properties"
_CALL_MS = 5000
_UNASKED_SECONDS = 5  # a key that was agreed to is there at once, unless the desktop is still starting
_OLD = (Gio.DBusError.UNKNOWN_METHOD, Gio.DBusError.UNKNOWN_INTERFACE)
_REPEAT_SECONDS = 2.0  # a held key repeats sooner than this, so a later press is a new one
_TRIGGERS = {"ScrollLock": "Scroll_Lock"}  # the others have the same name there
_DESCRIPTION = "Hold to dictate"
_MODIFIER = re.compile(r"<(\w+)>")  # GNOME writes <Control>j, where KDE Plasma writes Ctrl+J


def say(event: str, **more: str | float | None) -> None:
    print(json.dumps({"event": event, **more}), flush=True)


class Portal:
    """Everything is sent to, and accepted from, the program that owns the portal's name now, and no other."""

    registered_with = ""

    def __init__(self, bus: Gio.DBusConnection, on_lost: Callable[[], None]) -> None:
        """Raises GLib.Error if there is no portal."""
        self._bus = bus
        self._watched: list[int] = []
        self._request = ""  # the last one
        try:
            self._ask_bus("StartServiceByName", GLib.Variant("(su)", (_PORTAL, 0)))
        except GLib.Error:
            pass  # it may be running all the same
        self._owner = self._ask_bus("GetNameOwner", GLib.Variant("(s)", (_PORTAL,)))[0]
        self.call(_PROPERTIES, "Get", GLib.Variant("(ss)", (_SHORTCUTS, "version")))
        self._watched.append(bus.signal_subscribe(
            _DBUS, _DBUS, "NameOwnerChanged", _DBUS_PATH, _PORTAL, Gio.DBusSignalFlags.NONE,
            lambda *_: on_lost()))

    def _ask_bus(self, method: str, arguments: GLib.Variant) -> tuple:
        return self._bus.call_sync(_DBUS, _DBUS_PATH, _DBUS, method, arguments, None, Gio.DBusCallFlags.NONE, _CALL_MS,
                                   None).unpack()

    def register(self, app: str) -> str:
        """Tells it which app this is. Older portals can't be told, and work that out themselves. Returns what is wrong.

        A portal takes this once per connection.
        """
        if self._owner == Portal.registered_with:
            return ""
        try:
            self.call("org.freedesktop.host.portal.Registry", "Register", GLib.Variant("(sa{sv})", (app, {})))
        except GLib.Error as err:
            if not any(err.matches(Gio.dbus_error_quark(), code) for code in _OLD):
                return Gio.dbus_error_get_remote_error(err) or "no answer"
        Portal.registered_with = self._owner
        return ""

    def call(self, interface: str, method: str, arguments: GLib.Variant | None, path: str = _PATH) -> tuple:
        return self._bus.call_sync(self._owner, path, interface, method, arguments, None, Gio.DBusCallFlags.NONE,
                                   _CALL_MS, None).unpack()

    def watch(self, interface: str, signal: str, path: str, on_signal: Callable[..., None]) -> int:
        number = self._bus.signal_subscribe(self._owner, interface, signal, path, None, Gio.DBusSignalFlags.NONE,
                                            lambda *news: on_signal(*news[5].unpack()))
        self._watched.append(number)
        return number

    def request(self, method: str, make: Callable[[str], GLib.Variant],
                on_answer: Callable[[int, dict], None]) -> None:
        """It answers later, with a signal from an object whose name is known beforehand."""
        token = f"natterpad{secrets.token_hex(8)}"
        sender = self._bus.get_unique_name()[1:].replace(".", "_")
        self._request = path = f"{_PATH}/request/{sender}/{token}"
        self.watch("org.freedesktop.portal.Request", "Response", path, on_answer)
        self.call(_SHORTCUTS, method, make(token))

    def withdraw(self) -> None:
        """Takes the desktop's window away, if the last request has opened one."""
        if self._request:
            try:
                self.call("org.freedesktop.portal.Request", "Close", None, self._request)
            except GLib.Error:
                pass

    def close(self) -> None:
        for number in self._watched:
            self._bus.signal_unsubscribe(number)
        self._watched = []


class Away:
    """Whether the screen is locked, another user is using it, or the computer is about to sleep."""

    def __init__(self, on_change: Callable[[], None]) -> None:
        self._sleeping = False
        self._on_change = on_change
        try:
            self._bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
        except GLib.Error:
            self._bus = None
            return
        self._bus.set_exit_on_close(False)
        for interface, signal in (("org.freedesktop.login1.Manager", "PrepareForSleep"),
                                  (_PROPERTIES, "PropertiesChanged")):
            self._bus.signal_subscribe(_LOGIN, interface, signal, None, None, Gio.DBusSignalFlags.NONE, self._changed)

    def _changed(self, _bus: Gio.DBusConnection, _sender: str, _path: str, _interface: str, signal: str,
                 news: GLib.Variant) -> None:
        if signal == "PrepareForSleep":
            self._sleeping = news.unpack()[0]
        self._on_change()

    def __bool__(self) -> bool:
        return self._sleeping or self._session_away()

    def _session_away(self) -> bool:
        if not self._bus:
            return False
        try:
            session = self._get(f"/{_LOGIN.replace('.', '/')}/user/self", "User", "Display")[1]
            return self._get(session, "Session", "LockedHint") or not self._get(session, "Session", "Active")
        except (GLib.Error, TypeError):  # no such session, so nothing is known
            return False

    def _get(self, path: str, kind: str, name: str) -> object:
        return self._bus.call_sync(_LOGIN, path, _PROPERTIES, "Get", GLib.Variant("(ss)", (f"{_LOGIN}.{kind}", name)),
                                   None, Gio.DBusCallFlags.NONE, _CALL_MS, None).unpack()[0]


class Shortcut:
    """One key at a time, and each in a session of its own, as the portal wants."""

    def __init__(self, bus: Gio.DBusConnection, app: str, activity: ActivityWatch) -> None:
        self._bus, self._app, self._activity = bus, app, activity
        self._portal: Portal | None = None
        self._key = self._session = self._id = ""
        self._timer = 0
        self._no_session = "missing"  # why there is none, if the desktop refuses it
        self._down = False  # the desktop says that the key is held
        self._talking = False
        self._down_at = 0.0
        self._away = Away(self._leave)

    def use(self, key: str = "", ask: bool = False) -> None:
        self._end()
        if not key:
            return
        # A new id for each key, as the desktop keeps what was agreed for the old one.
        self._key, self._id = key, f"talk-{key}"
        self._no_session = "missing"
        if not ask:
            self._timer = GLib.timeout_add_seconds(_UNASKED_SECONDS, self._give_up)
        try:
            self._portal = Portal(self._bus, lambda: self._close("lost"))
            if error := self._portal.register(self._app):
                self._no_session = "unknown"
                say("unregistered", error=error)
            self._portal.request("CreateSession", lambda token: GLib.Variant("(a{sv})", ({
                "handle_token": GLib.Variant("s", token),
                "session_handle_token": GLib.Variant("s", f"natterpad{secrets.token_hex(8)}")},)),
                lambda code, results: self._bind(ask, code, results))
        except GLib.Error as err:
            self._fail(err)

    def _bind(self, ask: bool, code: int, results: dict) -> None:
        if code or not results.get("session_handle"):
            self._close(self._no_session)
            return
        self._session = results["session_handle"]
        self._portal.watch("org.freedesktop.portal.Session", "Closed", self._session, lambda *_: self._close("lost"))
        self._portal.watch(_SHORTCUTS, "Activated", _PATH, self._pressed)
        self._portal.watch(_SHORTCUTS, "Deactivated", _PATH, self._released)
        self._portal.watch(_SHORTCUTS, "ShortcutsChanged", _PATH, self._changed)
        wanted = [(self._id, {"description": GLib.Variant("s", _DESCRIPTION),
                              "preferred_trigger": GLib.Variant("s", _TRIGGERS.get(self._key, self._key))})]
        try:
            self._portal.request("BindShortcuts", lambda token: GLib.Variant(
                "(oa(sa{sv})sa{sv})", (self._session, wanted, "", {"handle_token": GLib.Variant("s", token)})),
                lambda code, results: self._agreed(ask, code, results))
        except GLib.Error as err:
            self._fail(err)

    def _fail(self, err: GLib.Error) -> None:
        if err.matches(Gio.io_error_quark(), Gio.IOErrorEnum.TIMED_OUT):
            if self._portal:
                self._portal.withdraw()
            self._close("slow")
        else:
            self._close(self._no_session)

    def _give_up(self) -> bool:
        """The desktop may be showing its window, which nobody asked for now. Take it away."""
        self._timer = 0
        self._portal.withdraw()
        self._close("slow")
        return GLib.SOURCE_REMOVE

    def _agreed(self, ask: bool, code: int, results: dict) -> None:
        self._stop_timer()
        if code or not self._name_key(results.get("shortcuts", [])):
            self._close("refused" if ask else "unasked")

    def _name_key(self, shortcuts: list) -> bool:
        """False if no key belongs to our shortcut any more."""
        name = dict(shortcuts).get(self._id, {}).get("trigger_description", "")
        if name:
            say("key", key=self._key, name=_MODIFIER.sub(r"\1+", name.removeprefix("Press ")))
        return bool(name)

    def _changed(self, session: str, shortcuts: list) -> None:
        """In the desktop's own settings."""
        if session == self._session and not self._name_key(shortcuts):
            self._close("refused")

    def _pressed(self, session: str, shortcut: str, at: int, *_: object) -> None:
        """Also comes again and again while the key is held."""
        if (session, shortcut) != (self._session, self._id):
            return
        self._activity.key_signal(at)
        now = GLib.get_monotonic_time() / 1e6
        repeat, self._down_at = self._down and now - self._down_at < _REPEAT_SECONDS, now
        if repeat:
            return
        self._stop_talking()  # the end of the last press was missed
        self._down = True
        if not self._away:
            self._talking = True
            say("press")

    def _released(self, session: str, shortcut: str, at: int, *_: object) -> None:
        if (session, shortcut) == (self._session, self._id):
            self._activity.key_signal(at)
            self._down = False
            self._stop_talking()

    def _leave(self) -> None:
        """Called when the user may have gone away. The key can still be held then."""
        if self._talking and self._away:
            self._stop_talking()

    def _stop_talking(self) -> None:
        if self._talking:
            self._talking = False
            say("release")

    def _close(self, why: str) -> None:
        self._end()
        say("closed", key=self._key, why=why)

    def _end(self) -> None:
        self._activity.stop()
        self._stop_timer()
        self._stop_talking()
        self._down = False
        portal, session = self._portal, self._session
        self._portal, self._session = None, ""
        if not portal:
            return
        portal.close()
        if session:
            try:
                portal.call("org.freedesktop.portal.Session", "Close", None, session)
            except GLib.Error:
                pass  # it has gone already

    def _stop_timer(self) -> None:
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0


class Requests:
    """Reads the input as it arrives. Several lines may come at once, and only the last key still matters."""

    def __init__(self, shortcut: Shortcut, activity: ActivityWatch, loop: GLib.MainLoop) -> None:
        self._shortcut = shortcut
        self._activity = activity
        self._loop = loop
        self._partial = b""
        GLib.io_add_watch(GLib.IOChannel.unix_new(sys.stdin.fileno()), GLib.PRIORITY_DEFAULT,
                          GLib.IOCondition.IN | GLib.IOCondition.HUP, self._read)

    def _read(self, _channel: GLib.IOChannel, _condition: GLib.IOCondition) -> bool:
        try:
            data = os.read(sys.stdin.fileno(), 65536)
            *lines, self._partial = (self._partial + data).split(b"\n")
            if keys := [request for request in map(json.loads, lines) if not self._is_about_others(request)]:
                self._shortcut.use(**keys[-1])
            if data:
                return GLib.SOURCE_CONTINUE
        except Exception:  # end, so that nothing is recorded on and a fresh one is started
            pass
        self._loop.quit()
        return GLib.SOURCE_REMOVE

    def _is_about_others(self, request: dict) -> bool:
        """Deals with it if so."""
        match request:
            case {"watch": seconds}:
                self._activity.start(seconds)
            case {"others": number}:
                self._activity.ask(lambda at: say("others", number=number, at=at))
            case _:
                return False
        return True


if __name__ == "__main__":
    session = Gio.bus_get_sync(Gio.BusType.SESSION)
    loop = GLib.MainLoop()
    activity = ActivityWatch(session)
    requests = Requests(Shortcut(session, sys.argv[1], activity), activity, loop)
    print("ready", flush=True)
    loop.run()
