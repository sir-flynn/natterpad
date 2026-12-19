// Says which screen the focused window is on, because Wayland doesn't tell ordinary apps.
// It shares the screen's name and nothing about the window.
import Gio from 'gi://Gio';

import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const NAME = 'io.github.sir_flynn.Natterpad';
const PATH = `/${NAME.replaceAll('.', '/')}`;
const INTERFACE = `
<node>
  <interface name="${NAME}">
    <method name="FocusedMonitor">
      <arg type="s" direction="out" name="connector"/>
    </method>
  </interface>
</node>`;

export default class NatterpadExtension extends Extension {
    enable() {
        this._object = Gio.DBusExportedObject.wrapJSObject(INTERFACE, this);
        this._object.export(Gio.DBus.session, PATH);
        this._owner = Gio.bus_own_name_on_connection(
            Gio.DBus.session, NAME, Gio.BusNameOwnerFlags.NONE, null, null);
    }

    disable() {
        Gio.bus_unown_name(this._owner);
        this._owner = null;
        this._object.unexport();
        this._object = null;
    }

    // The screen with the focused window, or the one with the mouse if there is none.
    FocusedMonitor() {
        const index = global.display.focus_window?.get_monitor() ?? global.display.get_current_monitor();
        const screen = global.backend.get_monitor_manager().get_logical_monitors()
            .find(monitor => monitor.get_number() === index);
        return screen?.get_monitors()[0]?.get_connector() ?? '';
    }
}
