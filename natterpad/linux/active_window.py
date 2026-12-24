"""Answers each line of input with the active window: a JSON list of its application name,
its identity, the seconds since any key or mouse was used (null when unknown), and its title
if the line says "title".

Run as a script by the system Python, which has the AT-SPI bindings that the
virtual environment lacks.
"""
import json
import sys

import gi

gi.require_version("Atspi", "2.0")
from gi.repository import Atspi, Gio, GLib  # noqa: E402  (the version must be chosen first)


def active_window(titled: bool) -> tuple[str, str, str]:
    desktop = Atspi.get_desktop(0)
    desktop.clear_cache()  # a long-lived process would otherwise see old focus
    for index in range(desktop.get_child_count()):
        try:
            app = desktop.get_child_at_index(index)
            window = _active_child(app) if app else None
            if window:
                title = titled and window.get_name()
                return app.get_name() or "", f"{app.get_process_id()}:{window.path}", title or ""
        except GLib.Error:
            continue  # one app that has quit or hung must not hide the others
    return "", "", ""


def _active_child(app: Atspi.Accessible) -> Atspi.Accessible | None:
    for index in range(app.get_child_count()):
        window = app.get_child_at_index(index)
        if window is not None and window.get_state_set().contains(Atspi.StateType.ACTIVE):
            return window
    return None


def idle_seconds(bus: Gio.DBusConnection) -> float | None:
    """GNOME says when input last happened, but not what it was."""
    name = "org.gnome.Mutter.IdleMonitor"
    try:
        reply = bus.call_sync(name, "/org/gnome/Mutter/IdleMonitor/Core", name, "GetIdletime",
                              None, None, Gio.DBusCallFlags.NONE, 500, None)
    except GLib.Error:
        return None
    return reply.unpack()[0] / 1000


def check_accessibility(bus: Gio.DBusConnection) -> None:
    """Raises GLib.Error if the desktop can't be asked. Atspi itself would then crash, which takes a second."""
    name = "org.a11y.Bus"
    reply = bus.call_sync(name, "/org/a11y/bus", name, "GetAddress", None, None, Gio.DBusCallFlags.NONE, 500, None)
    flags = Gio.DBusConnectionFlags
    Gio.DBusConnection.new_for_address_sync(reply.unpack()[0], flags.AUTHENTICATION_CLIENT
                                            | flags.MESSAGE_BUS_CONNECTION, None, None).close_sync(None)


if __name__ == "__main__":
    session_bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    try:
        check_accessibility(session_bus)
    except GLib.Error:
        sys.exit("the desktop's accessibility service can't be reached")
    Atspi.init()
    for request in sys.stdin:
        name, identity, window_title = active_window(request.strip() == "title")
        print(json.dumps([name, identity, idle_seconds(session_bus), window_title]), flush=True)
