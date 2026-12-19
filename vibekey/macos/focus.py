"""The focused window, and the one under the mouse pointer."""
from functools import lru_cache
from itertools import count

import Quartz
from AppKit import NSRunningApplication, NSWorkspace
from ApplicationServices import (
    AXUIElementCopyAttributeValue, AXUIElementCopyElementAtPosition, AXUIElementCreateApplication,
    AXUIElementCreateSystemWide, AXUIElementGetPid, AXUIElementSetMessagingTimeout,
)

from .carbon import is_secure_event_input_enabled

_PASSWORD_FIELD = "password field"
_ANSWER_SECONDS = 0.25  # an app that has hung must not hold up the talk key
_TERMINALS = {
    "com.apple.Terminal", "com.googlecode.iterm2", "net.kovidgoyal.kitty", "org.alacritty",
    "com.mitchellh.ghostty", "com.github.wez.wezterm", "dev.warp.Warp-Stable", "co.zeit.hyper", "org.tabby",
}
_MOUSE_DOWN = (Quartz.kCGEventLeftMouseDown, Quartz.kCGEventRightMouseDown, Quartz.kCGEventOtherMouseDown)


class MacFocus:
    """What macOS reports about the focused window. Windows are named by process and number."""

    def __init__(self) -> None:
        self._system = AXUIElementCreateSystemWide()
        AXUIElementSetMessagingTimeout(self._system, _ANSWER_SECONDS)  # this one sets it for every app

    def window(self) -> str:
        """An identity which stays the same when the window's title changes."""
        app = _attribute(self._system, "AXFocusedApplication")
        if app is None:  # macOS often declines to say, so ask which app is in front
            front = NSWorkspace.sharedWorkspace().frontmostApplication()
            if front is None:
                return _identity(0, None)
            app = AXUIElementCreateApplication(front.processIdentifier())
        pid = _pid(app)
        if is_secure_event_input_enabled() and not self.is_terminal(_identity(pid, None)):
            # Terminals can hide the keyboard all the time. The number makes every answer different,
            # so no phrase can ever belong to a password field.
            return f"{_PASSWORD_FIELD} {next(_numbers)}"
        return _identity(pid, _attribute(app, "AXFocusedWindow"))

    def in_password_field(self) -> bool:
        return self.window().startswith(_PASSWORD_FIELD)

    def window_at(self, x: float, y: float) -> str:
        error, element = AXUIElementCopyElementAtPosition(self._system, x, y, None)
        if error or element is None:
            return ""
        window = element if _attribute(element, "AXRole") == "AXWindow" else _attribute(element, "AXWindow")
        return _identity(_pid(element), window)

    def last_activity(self) -> float | None:
        """Unknown here. OtherKeys and PhraseWatch report keys and clicks as they happen."""
        return None

    def clicks_move_cursor(self) -> bool:
        """False in a terminal, where clicking to return leaves the cursor where it was."""
        return not self.is_terminal(self.window())

    def is_terminal(self, window: str) -> bool:
        pid = window.partition(":")[0]
        app = NSRunningApplication.runningApplicationWithProcessIdentifier_(int(pid)) if pid.isdigit() else None
        return app is not None and app.bundleIdentifier() in _TERMINALS


class MousePointer:
    """Reads how many clicks there have been, so mouse events themselves are never watched."""

    def __init__(self, focus: MacFocus) -> None:
        self._focus = focus
        self._clicks = self._count()

    @staticmethod
    def _count() -> int:
        return sum(Quartz.CGEventSourceCounterForEventType(Quartz.kCGEventSourceStateHIDSystemState, kind)
                   for kind in _MOUSE_DOWN)

    def clicked(self) -> bool:
        before, self._clicks = self._clicks, self._count()
        return self._clicks != before

    def window(self) -> str:
        place = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
        return self._focus.window_at(place.x, place.y)


_numbers = count(1)


@lru_cache(maxsize=256)
def _number(_window) -> int:
    """The same number for the same window. macOS has no public identity for it."""
    return next(_numbers)


def _identity(pid: int, window) -> str:
    """Never empty, so a phrase is always tied to what was focused."""
    return f"{pid}:{_number(window) if window is not None else 0}"


def _pid(element) -> int:
    return AXUIElementGetPid(element, None)[1]


def _attribute(element, name: str):
    error, value = AXUIElementCopyAttributeValue(element, name, None)
    return None if error else value
