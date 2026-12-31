"""A desktop portal for test_linux_shortcut_portal.py. Run by the system Python on a private bus.

It obeys one JSON list per line, and prints what it is asked as JSON lines. It also owns the names of the login manager
and of GNOME's idle monitor.
"""
import json
import sys
import time

from gi.repository import Gio, GLib

_NAME, _PATH = "org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop"
_SHORTCUTS, _LOGIN = "org.freedesktop.portal.GlobalShortcuts", "org.freedesktop.login1"
_SCREEN = "/org/freedesktop/login1/session/_31"
_IDLE, _IDLE_PATH = "org.gnome.Mutter.IdleMonitor", "/org/gnome/Mutter/IdleMonitor/Core"
_XML = Gio.DBusNodeInfo.new_for_xml(f"""
<node>
  <interface name="org.freedesktop.host.portal.Registry">
    <method name="Register"><arg type="s" direction="in"/><arg type="a{{sv}}" direction="in"/></method>
  </interface>
  <interface name="{_SHORTCUTS}">
    <property name="version" type="u" access="read"/>
    <method name="CreateSession"><arg type="a{{sv}}" direction="in"/><arg type="o" direction="out"/></method>
    <method name="BindShortcuts">
      <arg type="o" direction="in"/><arg type="a(sa{{sv}})" direction="in"/><arg type="s" direction="in"/>
      <arg type="a{{sv}}" direction="in"/><arg type="o" direction="out"/>
    </method>
  </interface>
  <interface name="org.freedesktop.portal.Request"><method name="Close"/></interface>
  <interface name="org.freedesktop.portal.Session"><method name="Close"/></interface>
  <interface name="{_LOGIN}.User"><property name="Display" type="(so)" access="read"/></interface>
  <interface name="{_LOGIN}.Session">
    <property name="LockedHint" type="b" access="read"/><property name="Active" type="b" access="read"/>
  </interface>
  <interface name="{_IDLE}">
    <method name="AddUserActiveWatch"><arg type="u" direction="out"/></method>
    <method name="GetIdletime"><arg type="t" direction="out"/></method>
  </interface>
</node>""")


def say(**news) -> None:
    print(json.dumps(news), flush=True)


class Desktop:
    def __init__(self, bus: Gio.DBusConnection) -> None:
        self._bus = bus
        self._name = 0
        self._client = self._session = self._request = ""
        self._known = True  # the app that registers
        self._silent = False
        self._state = {"LockedHint": False, "Active": True}
        self._used_at = time.monotonic()
        self._questions = 0  # about how long nothing was used
        self._watch, self._waiting = 0, False  # the last one that was asked for, and whether it is still to be told
        for path, interface in ((_PATH, "org.freedesktop.host.portal.Registry"), (_PATH, _SHORTCUTS),
                                ("/org/freedesktop/login1/user/self", f"{_LOGIN}.User"),
                                (_SCREEN, f"{_LOGIN}.Session"), (_IDLE_PATH, _IDLE)):
            self._offer(path, interface)
        Gio.bus_own_name_on_connection(bus, _IDLE, Gio.BusNameOwnerFlags.NONE, None, None)
        Gio.bus_own_name_on_connection(bus, _LOGIN, Gio.BusNameOwnerFlags.NONE, None, None)

    def _offer(self, path: str, interface: str) -> None:
        self._bus.register_object(path, _XML.lookup_interface(interface), self._called, self._read, None)

    def _read(self, _bus, _sender, _path, _interface, name) -> GLib.Variant:
        if name == "version":
            return GLib.Variant("u", 2)
        if name == "Display":
            return GLib.Variant("(so)", ("1", _SCREEN))
        return GLib.Variant("b", self._state[name])

    def _called(self, _bus, sender, path, interface, method, arguments, invocation) -> None:
        if interface == _IDLE:
            invocation.return_value(self._tell_idle(method))
            return
        self._client, given = sender, arguments.unpack()
        if method in ("Register", "Close"):
            say(**{method: given[0] if given else interface.rpartition(".")[2]})
            if method == "Register" and not self._known:
                invocation.return_dbus_error("org.freedesktop.portal.Error.Failed", "App info not found")
                return
            invocation.return_value(None)
            return
        options = given[-1]
        self._request = f"{_PATH}/request/{sender[1:].replace('.', '_')}/{options['handle_token']}"
        self._offer(self._request, "org.freedesktop.portal.Request")
        if method == "BindShortcuts" and self._silent:
            say(bind=given[1])
            return
        invocation.return_value(GLib.Variant("(o)", (self._request,)))
        if method == "CreateSession" and not self._known:
            self._answer(2, {})
        elif method == "CreateSession":
            self._session = f"{_PATH}/session/{sender[1:].replace('.', '_')}/{options['session_handle_token']}"
            self._offer(self._session, "org.freedesktop.portal.Session")
            self._answer(0, {"session_handle": GLib.Variant("s", self._session)})
        else:
            say(bind=given[1])

    def _tell_idle(self, method: str) -> GLib.Variant:
        if method == "GetIdletime":
            self._questions += 1
            return GLib.Variant("(t)", (int(1000 * (time.monotonic() - self._used_at)),))
        self._watch, self._waiting = self._watch + 1, True
        return GLib.Variant("(u)", (self._watch,))

    def _answer(self, code: int, results: dict) -> None:
        self._send(self._bus, self._request, "org.freedesktop.portal.Request", "Response",
                   GLib.Variant("(ua{sv})", (code, results)))

    def _send(self, bus, path: str, interface: str, signal: str, arguments: GLib.Variant) -> None:
        bus.emit_signal(None, path, interface, signal, arguments)

    def obey(self, command: str, *values) -> None:
        getattr(self, command)(*values)
        self._bus.flush_sync()
        say(done=command)

    def start(self) -> None:
        if not self._name:
            self._name = Gio.bus_own_name_on_connection(self._bus, _NAME, Gio.BusNameOwnerFlags.NONE, None, None)

    def forget_app(self) -> None:
        self._known = False

    def fall_silent(self) -> None:
        """It takes the request, and may open its window, but never replies."""
        self._silent = True

    def stop(self) -> None:
        Gio.bus_unown_name(self._name)
        self._name = 0

    def agree(self, shortcut: str, trigger: str) -> None:
        self._answer(0, {"shortcuts": GLib.Variant("a(sa{sv})", _list(shortcut, trigger))})

    def refuse(self) -> None:
        self._answer(1, {})

    def change(self, shortcut: str, trigger: str) -> None:
        self._send(self._bus, _PATH, _SHORTCUTS, "ShortcutsChanged",
                   GLib.Variant("(oa(sa{sv}))", (self._session, _list(shortcut, trigger))))

    def use(self) -> None:
        """Any key or the mouse, which the desktop counts as activity."""
        self._used_at = time.monotonic()
        if self._waiting:
            self._waiting = False
            self._send(self._bus, _IDLE_PATH, _IDLE, "WatchFired", GLib.Variant("(u)", (self._watch,)))

    def talk(self, *downs: bool) -> None:
        """The talk key F9, as GNOME deals with it: held for a while, it is pressed again and again."""
        for down in downs:
            at = int(1000 * time.monotonic())
            self.use()
            self.key("talk-F9", down, at=at)
            until = time.monotonic() + 0.025
            while time.monotonic() < until:  # it still answers meanwhile
                GLib.MainContext.default().iteration(False)
                time.sleep(0.0005)

    def count_questions(self) -> None:
        say(questions=self._questions)

    def hang(self, seconds: float) -> None:
        time.sleep(seconds)

    def key(self, shortcut: str, down: bool, session: str = "", stranger: bool = False, at: int = 0) -> None:
        """stranger sends it from another program, which can use any path and interface."""
        bus = self._bus
        if stranger:
            address = Gio.dbus_address_get_for_bus_sync(Gio.BusType.SESSION)
            bus = Gio.DBusConnection.new_for_address_sync(
                address, Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION)
        self._send(bus, _PATH, _SHORTCUTS, "Activated" if down else "Deactivated",
                   GLib.Variant("(osta{sv})", (session or self._session, shortcut, at, {})))
        bus.flush_sync()

    def end_session(self) -> None:
        self._send(self._bus, self._session, "org.freedesktop.portal.Session", "Closed", GLib.Variant("(a{sv})", ({},)))

    def screen(self, name: str, value: bool) -> None:
        """Locks it, or gives it to another user."""
        self._state[name] = value
        self._send(self._bus, _SCREEN, "org.freedesktop.DBus.Properties", "PropertiesChanged",
                   GLib.Variant("(sa{sv}as)", (f"{_LOGIN}.Session", {name: GLib.Variant("b", value)}, [])))

    def sleep(self, now: bool) -> None:
        self._send(self._bus, "/org/freedesktop/login1", f"{_LOGIN}.Manager", "PrepareForSleep",
                   GLib.Variant("(b)", (now,)))


def _list(shortcut: str, trigger: str) -> list:
    told = {"trigger_description": GLib.Variant("s", trigger)} if trigger else {}
    return [(shortcut, {"description": GLib.Variant("s", "Hold to dictate"), **told})]


if __name__ == "__main__":
    session = Gio.bus_get_sync(Gio.BusType.SESSION)
    loop = GLib.MainLoop()
    desktop = Desktop(session)

    def read(channel, _condition) -> bool:
        if line := channel.readline():
            desktop.obey(*json.loads(line))
            return GLib.SOURCE_CONTINUE
        loop.quit()
        return GLib.SOURCE_REMOVE

    GLib.io_add_watch(sys.stdin, GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN | GLib.IOCondition.HUP, read)
    say(ready=True)
    loop.run()
