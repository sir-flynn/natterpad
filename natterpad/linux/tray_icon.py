"""Puts the toad in the top bar. Run as a script by the system Python, which has D-Bus.

Each line of input is a JSON object: {"status": "Ready", "pictures": [[size, base64], ...],
"menu": [[label, item, visible], ...]} shows them, and {} ends the script.
It prints {"item": "stats", "token": ""} when an item is chosen.

The icon is a StatusNotifierItem and its menu a com.canonical.dbusmenu, which KDE, GNOME's AppIndicator
extension and most other bars show. Where there is nothing to show it, this waits for that to start.
"""
import base64
import json
import os
import sys

from gi.repository import Gio, GLib

_WATCHER = "org.kde.StatusNotifierWatcher"
_ITEM, _ITEM_PATH = "org.kde.StatusNotifierItem", "/StatusNotifierItem"
_MENU, _MENU_PATH = "com.canonical.dbusmenu", "/StatusNotifierItem/Menu"
# Without Activate, a click opens the menu at once.
_INTERFACES = Gio.DBusNodeInfo.new_for_xml(f"""
<node>
  <interface name="{_ITEM}">
    <property name="Category" type="s" access="read"/>
    <property name="Id" type="s" access="read"/>
    <property name="Title" type="s" access="read"/>
    <property name="Status" type="s" access="read"/>
    <property name="WindowId" type="i" access="read"/>
    <property name="IconName" type="s" access="read"/>
    <property name="IconPixmap" type="a(iiay)" access="read"/>
    <property name="ToolTip" type="(sa(iiay)ss)" access="read"/>
    <property name="ItemIsMenu" type="b" access="read"/>
    <property name="Menu" type="o" access="read"/>
    <method name="ProvideXdgActivationToken"><arg type="s" direction="in"/></method>
    <signal name="NewIcon"/>
    <signal name="NewToolTip"/>
  </interface>
  <interface name="{_MENU}">
    <property name="Version" type="u" access="read"/>
    <property name="TextDirection" type="s" access="read"/>
    <property name="Status" type="s" access="read"/>
    <property name="IconThemePath" type="as" access="read"/>
    <method name="GetLayout">
      <arg type="i" direction="in"/><arg type="i" direction="in"/><arg type="as" direction="in"/>
      <arg type="u" direction="out"/><arg type="(ia{{sv}}av)" direction="out"/>
    </method>
    <method name="GetGroupProperties">
      <arg type="ai" direction="in"/><arg type="as" direction="in"/><arg type="a(ia{{sv}})" direction="out"/>
    </method>
    <method name="GetProperty">
      <arg type="i" direction="in"/><arg type="s" direction="in"/><arg type="v" direction="out"/>
    </method>
    <method name="Event">
      <arg type="i" direction="in"/><arg type="s" direction="in"/><arg type="v" direction="in"/>
      <arg type="u" direction="in"/>
    </method>
    <method name="EventGroup"><arg type="a(isvu)" direction="in"/><arg type="ai" direction="out"/></method>
    <method name="AboutToShow"><arg type="i" direction="in"/><arg type="b" direction="out"/></method>
    <method name="AboutToShowGroup">
      <arg type="ai" direction="in"/><arg type="ai" direction="out"/><arg type="ai" direction="out"/>
    </method>
    <signal name="ItemsPropertiesUpdated"><arg type="a(ia{{sv}})"/><arg type="a(ias)"/></signal>
    <signal name="LayoutUpdated"><arg type="u"/><arg type="i"/></signal>
  </interface>
</node>""")


class Menu:
    """The rows always stay in the same places, numbered from 1, so only their properties ever change."""

    def __init__(self, bus: Gio.DBusConnection) -> None:
        self._bus = bus
        self._rows: list = []
        self._token = ""

    def show(self, rows: list) -> None:
        changed = [(number, _properties(row)) for number, row in enumerate(rows, 1)
                   if self._rows and row != self._rows[number - 1]]
        self._rows = rows
        if changed:
            self._bus.emit_signal(None, _MENU_PATH, _MENU, "ItemsPropertiesUpdated",
                                  GLib.Variant("(a(ia{sv})a(ias))", (changed, [])))

    def use_token(self, token: str) -> None:
        """It lets the program that the next choice opens come to the front."""
        self._token = token

    def property(self, name: str) -> GLib.Variant:
        return {"Version": GLib.Variant("u", 3), "TextDirection": GLib.Variant("s", "ltr"),
                "Status": GLib.Variant("s", "normal"), "IconThemePath": GLib.Variant("as", [])}[name]

    def call(self, method: str, arguments: tuple) -> GLib.Variant | None:
        match method, arguments:
            case "GetLayout", (parent, depth, _):
                rows = self._numbered() if parent == 0 and depth != 0 else {}
                children = [GLib.Variant("(ia{sv}av)", (number, _properties(row), [])) for number, row in rows.items()]
                return GLib.Variant("(u(ia{sv}av))", (1, (parent, self._properties(parent), children)))
            case "GetGroupProperties", (numbers, _):
                wanted = [number for number in numbers or self._numbered() if self._exists(number)]
                return GLib.Variant("(a(ia{sv}))", ([(number, self._properties(number)) for number in wanted],))
            case "GetProperty", (number, name):
                return GLib.Variant("(v)", (self._properties(number)[name],))
            case "Event", (number, kind, *_):
                self._event(number, kind)
            case "EventGroup", (events,):
                for number, kind, *_ in events:
                    self._event(number, kind)
                return GLib.Variant("(ai)", ([],))
            case "AboutToShow", _:
                return GLib.Variant("(b)", (False,))
            case "AboutToShowGroup", _:
                return GLib.Variant("(aiai)", ([], []))
        return None

    def _numbered(self) -> dict[int, list]:
        return dict(enumerate(self._rows, 1))

    def _exists(self, number: int) -> bool:
        return 0 <= number <= len(self._rows)

    def _properties(self, number: int) -> dict[str, GLib.Variant]:
        if number == 0:
            return {"children-display": GLib.Variant("s", "submenu")}
        return _properties(self._numbered()[number])

    def _event(self, number: int, kind: str) -> None:
        row = self._numbered().get(number)
        if kind == "clicked" and row and row[1]:
            print(json.dumps({"item": row[1], "token": self._token}), flush=True)
            self._token = ""


def _properties(row: list) -> dict[str, GLib.Variant]:
    label, item, visible = row
    if not label:
        return {"type": GLib.Variant("s", "separator")}
    return {"label": GLib.Variant("s", label.replace("_", "__")),  # a single one would underline the next letter
            "enabled": GLib.Variant("b", item is not None), "visible": GLib.Variant("b", visible)}


class Icon:
    def __init__(self, bus: Gio.DBusConnection) -> None:
        self._bus = bus
        self._menu = Menu(bus)
        self._status = ""
        self._pictures: list = []
        self._watching = 0

    def show(self, status: str, pictures: list, menu: list) -> None:
        self._menu.show(menu)
        if pictures != self._pictures:
            self._pictures = pictures
            self._announce("NewIcon")
        if status != self._status:
            self._status = status
            self._announce("NewToolTip")
        if not self._watching:
            self._publish()

    def _announce(self, signal: str) -> None:
        self._bus.emit_signal(None, _ITEM_PATH, _ITEM, signal, None)

    def _publish(self) -> None:
        for path, interface, call, read in (
                (_ITEM_PATH, _ITEM, self._call, self._property),
                (_MENU_PATH, _MENU, self._menu.call, self._menu.property)):
            self._bus.register_object(path, _INTERFACES.lookup_interface(interface), _answer(call),
                                      lambda _bus, _sender, _path, _interface, name, read=read: read(name), None)
        self._watching = Gio.bus_watch_name_on_connection(self._bus, _WATCHER, Gio.BusNameWatcherFlags.NONE,
                                                          self._register, None)

    def _register(self, _bus: Gio.DBusConnection, _name: str, owner: str) -> None:
        """Called whenever the bar starts, or starts again."""
        self._bus.call(owner, "/StatusNotifierWatcher", _WATCHER, "RegisterStatusNotifierItem",
                       GLib.Variant("(s)", (self._bus.get_unique_name(),)), None, Gio.DBusCallFlags.NONE, -1, None,
                       None)

    def _call(self, _method: str, arguments: tuple) -> None:
        self._menu.use_token(*arguments)

    def _property(self, name: str) -> GLib.Variant:
        pictures = [(size, size, base64.b64decode(pixels)) for size, pixels in self._pictures]
        return {"Category": GLib.Variant("s", "ApplicationStatus"), "Id": GLib.Variant("s", "natterpad"),
                "Title": GLib.Variant("s", "Natterpad"), "Status": GLib.Variant("s", "Active"),
                "WindowId": GLib.Variant("i", 0), "IconName": GLib.Variant("s", ""),
                "IconPixmap": GLib.Variant("a(iiay)", pictures),
                "ToolTip": GLib.Variant("(sa(iiay)ss)", ("", [], "Natterpad", self._status)),
                "ItemIsMenu": GLib.Variant("b", True), "Menu": GLib.Variant("o", _MENU_PATH)}[name]


def _answer(call):
    def answer(_bus, _sender, _path, _interface, method, arguments, invocation) -> None:
        try:
            invocation.return_value(call(method, arguments.unpack()))
        except KeyError:
            invocation.return_dbus_error("org.freedesktop.DBus.Error.InvalidArgs", "there is no such item")
    return answer


class Requests:
    """Reads the input as it arrives. Several lines may come at once, and only the last one still matters."""

    def __init__(self, icon: Icon, loop: GLib.MainLoop) -> None:
        self._icon = icon
        self._loop = loop
        self._partial = b""
        GLib.io_add_watch(GLib.IOChannel.unix_new(sys.stdin.fileno()), GLib.PRIORITY_DEFAULT,
                          GLib.IOCondition.IN | GLib.IOCondition.HUP, self._read)

    def _read(self, _channel: GLib.IOChannel, _condition: GLib.IOCondition) -> bool:
        try:
            if self._obey(os.read(sys.stdin.fileno(), 65536)):
                return GLib.SOURCE_CONTINUE
        except Exception:  # end, so that a fresh one is started
            pass
        self._loop.quit()
        return GLib.SOURCE_REMOVE

    def _obey(self, data: bytes) -> bool:
        """False to end."""
        *lines, self._partial = (self._partial + data).split(b"\n")
        request = json.loads(lines[-1]) if lines else None
        if request:
            self._icon.show(**request)
        return bool(data) and request != {}


if __name__ == "__main__":
    session = Gio.bus_get_sync(Gio.BusType.SESSION)
    loop = GLib.MainLoop()
    requests = Requests(Icon(session), loop)
    print("ready", flush=True)
    loop.run()
