"""Which delete-word chord the focused window understands.

Terminals (VTE) turn Alt+Backspace into the readline/TUI kill-word sequence.
GTK, Chromium, and Electron turn Ctrl+Backspace into delete-previous-word.
A burst of plain Backspaces is not used: the focused app drops some of them,
so one press removes an arbitrary number of characters.
"""
import logging

log = logging.getLogger(__name__)

# AT-SPI application names that translate Ctrl+Backspace into a single
# backspace, and Alt+Backspace into delete-word.
_TERMINALS = {
    "ptyxis",
    "org.gnome.ptyxis",
    "gnome-terminal",
    "gnome-terminal-server",
    "kgx",
    "org.gnome.console",
    "tilix",
    "terminator",
    "blackbox",
    "xfce4-terminal",
    "mate-terminal",
    "xterm",
}


def modifier_for_app(name: str | None) -> str:
    """'alt' in a terminal, 'ctrl' in a graphical app, 'alt' when focus is unknown.

    Ptyxis does not report focus while toolkit accessibility is off, and that
    is the usual dictation target, so an unknown window gets the terminal chord.
    """
    if name is None or name.casefold() in _TERMINALS:
        return "alt"
    return "ctrl"


def focused_app_name() -> str | None:
    """Application name of the window AT-SPI marks active, or None."""
    try:
        import gi

        gi.require_version("Atspi", "2.0")
        from gi.repository import Atspi
    except Exception:
        log.debug("AT-SPI is unavailable", exc_info=True)
        return None
    try:
        Atspi.init()
        desktop = Atspi.get_desktop(0)
        active = Atspi.StateType.ACTIVE
        for index in range(desktop.get_child_count()):
            app = desktop.get_child_at_index(index)
            if app is None:
                continue
            for child in range(app.get_child_count()):
                window = app.get_child_at_index(child)
                if window is not None and window.get_state_set().contains(active):
                    return app.get_name()
    except Exception:
        log.debug("focused window lookup failed", exc_info=True)
    return None
