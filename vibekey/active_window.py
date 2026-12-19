"""Prints the application name of the active window, then an identity for that window.

Run as a script by the system Python, which has the AT-SPI bindings that the
virtual environment lacks.
"""
import gi

gi.require_version("Atspi", "2.0")
from gi.repository import Atspi  # noqa: E402  (the version must be chosen first)


def active_window() -> tuple[str, str]:
    Atspi.init()
    desktop = Atspi.get_desktop(0)
    for index in range(desktop.get_child_count()):
        app = desktop.get_child_at_index(index)
        if app is None:
            continue
        for child in range(app.get_child_count()):
            window = app.get_child_at_index(child)
            if window is not None and window.get_state_set().contains(Atspi.StateType.ACTIVE):
                return app.get_name() or "", f"{app.get_process_id()}:{window.path}"
    return "", ""


if __name__ == "__main__":
    print(*active_window(), sep="\n")
