"""A top bar for test_linux_tray_icon.py. Run by the system Python on a private bus.

It obeys one JSON list per line, and prints what it sees as JSON lines.
"""
import json
import sys

from gi.repository import Gio, GLib

_NAME, _PATH = "org.kde.StatusNotifierWatcher", "/StatusNotifierWatcher"
_WATCHER = Gio.DBusNodeInfo.new_for_xml(f"""
<node><interface name="{_NAME}">
  <method name="RegisterStatusNotifierItem"><arg type="s" direction="in"/></method>
</interface></node>""").interfaces[0]


def say(**news) -> None:
    print(json.dumps(news), flush=True)


class Bar:
    def __init__(self, bus: Gio.DBusConnection) -> None:
        self._bus = bus
        self._icon = ""
        self._name = 0
        bus.register_object(_PATH, _WATCHER, self._registered, None, None)
        bus.signal_subscribe(None, None, None, None, None, Gio.DBusSignalFlags.NONE, self._signalled)

    def obey(self, command: str, *values) -> None:
        getattr(self, command)(*values)

    def start(self) -> None:
        self._name = Gio.bus_own_name_on_connection(self._bus, _NAME, Gio.BusNameOwnerFlags.NONE, None, None)

    def stop(self) -> None:
        Gio.bus_unown_name(self._name)
        say(stopped=True)

    def look(self) -> None:
        shown = self._call("/StatusNotifierItem", "org.freedesktop.DBus.Properties", "GetAll",
                           GLib.Variant("(s)", ("org.kde.StatusNotifierItem",)))[0]
        shown["IconPixmap"] = [[across, down, bytes(pixels).hex()] for across, down, pixels in shown["IconPixmap"]]
        self._menu = shown["Menu"]
        say(shown=shown)

    def layout(self) -> None:
        _, (_, root, children) = self._ask("GetLayout", GLib.Variant("(iias)", (0, -1, [])))
        say(root=root, rows=[[number, properties] for number, properties, _ in children])

    def properties(self, *numbers: int) -> None:
        say(properties=self._ask("GetGroupProperties", GLib.Variant("(aias)", (numbers, [])))[0])

    def click(self, number: int, kind: str = "clicked", token: str = "") -> None:
        if token:
            self._call("/StatusNotifierItem", "org.kde.StatusNotifierItem", "ProvideXdgActivationToken",
                       GLib.Variant("(s)", (token,)))
        self._ask("Event", GLib.Variant("(isvu)", (number, kind, GLib.Variant("i", 0), 0)))
        say(clicked=number)

    def wrong(self) -> None:
        try:
            self._ask("GetProperty", GLib.Variant("(is)", (99, "label")))
        except GLib.Error as err:
            say(refused=Gio.DBusError.get_remote_error(err))

    def _ask(self, method: str, arguments: GLib.Variant) -> tuple:
        return self._call(self._menu, "com.canonical.dbusmenu", method, arguments)

    def _call(self, path: str, interface: str, method: str, arguments: GLib.Variant) -> tuple:
        return self._bus.call_sync(self._icon, path, interface, method, arguments, None, Gio.DBusCallFlags.NONE,
                                   2000, None).unpack()

    def _registered(self, _bus, sender, _path, _interface, _method, arguments, invocation) -> None:
        self._icon = arguments.unpack()[0]
        invocation.return_value(None)
        say(registered=self._icon == sender)

    def _signalled(self, _bus, sender, _path, _interface, signal, arguments) -> None:
        if sender == self._icon:
            say(signal=signal, arguments=arguments.unpack())


if __name__ == "__main__":
    bar = Bar(Gio.bus_get_sync(Gio.BusType.SESSION))
    commands = GLib.IOChannel.unix_new(sys.stdin.fileno())
    loop = GLib.MainLoop()

    def read(channel: GLib.IOChannel, _condition: GLib.IOCondition) -> bool:
        line = channel.readline()
        if not line:
            loop.quit()
            return False
        bar.obey(*json.loads(line))
        return True

    GLib.io_add_watch(commands, GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN | GLib.IOCondition.HUP, read)
    say(ready=True)
    loop.run()
