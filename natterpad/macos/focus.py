"""The focused window, and the one under the mouse pointer."""
from functools import lru_cache
from itertools import count
from threading import Lock

import Quartz
from AppKit import NSRunningApplication, NSWorkspace
from ApplicationServices import (
    AXUIElementCopyAttributeValue, AXUIElementCopyElementAtPosition, AXUIElementCreateApplication,
    AXUIElementCreateSystemWide, AXUIElementGetPid, AXUIElementSetMessagingTimeout, kAXErrorCannotComplete,
)

from ..email_place import is_email
from .carbon import is_secure_event_input_enabled

_ANSWER_SECONDS = 0.25  # an app that has hung must not hold up the talk key
_TRIES = 3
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
        self._known: dict[int, str] = {}  # the last window each app reported

    def window(self) -> str | None:
        """An identity which stays the same when the window's title changes. None if the app doesn't say."""
        app = self._app()
        pid = None if app is None else _pid(app)
        if self._hides_keys(pid):
            return f"password field {next(_numbers)}"  # a new name each time, so no phrase can belong to one
        if app is None:
            return None
        for _ in range(_TRIES):
            error, window = AXUIElementCopyAttributeValue(app, "AXFocusedWindow", None)
            if error != kAXErrorCannotComplete:
                self._known[pid] = _identity(pid, None if error else window)
                return self._known[pid]
        return self._known.get(pid)  # a busy app has not changed its window

    def in_email(self) -> bool:
        app = self._app()
        program = app and NSRunningApplication.runningApplicationWithProcessIdentifier_(_pid(app))
        window = program and _attribute(app, "AXFocusedWindow")
        return bool(program) and is_email(program.bundleIdentifier() or "",
                                          (window and _attribute(window, "AXTitle")) or "")

    def in_password_field(self) -> bool:
        if not is_secure_event_input_enabled():
            return False
        return self._hides_keys(self.app())

    def app(self) -> int | None:
        """The process number of the app in use."""
        app = self._app()
        return None if app is None else _pid(app)

    def _app(self):
        app = _attribute(self._system, "AXFocusedApplication")
        if app is None:  # macOS often declines to say, so ask which app is in front
            front = NSWorkspace.sharedWorkspace().frontmostApplication()
            app = front and AXUIElementCreateApplication(front.processIdentifier())
        return app

    def _hides_keys(self, pid: int | None) -> bool:
        """As password fields do. Terminals can be set to do it all the time, so they don't count."""
        return is_secure_event_input_enabled() and (pid is None or not _is_terminal(pid))

    def window_at(self, x: float, y: float) -> str:
        """Empty if unknown."""
        error, element = AXUIElementCopyElementAtPosition(self._system, x, y, None)
        if error or element is None:
            return ""
        window = element if _attribute(element, "AXRole") == "AXWindow" else _attribute(element, "AXWindow")
        return _identity(_pid(element), window) if window is not None else ""

    def place(self) -> tuple[str, str]:
        return "", ""  # writing styles don't work here yet

    def text_box(self) -> str:
        return ""

    def last_activity(self) -> float | None:
        """Unknown here. OtherKeys and PhraseWatch report keys and clicks as they happen."""
        return None

    def clicks_move_cursor(self) -> bool:
        """False in a terminal, where clicking to return leaves the cursor where it was."""
        return not self.is_terminal(self.window())

    def is_terminal(self, window: str | None) -> bool:
        """About the app in use if its window is unknown."""
        pid = str(self.app()) if window is None else window.partition(":")[0]
        return pid.isdigit() and _is_terminal(int(pid))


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

    def window(self) -> str | None:
        """The focused one when it is unknown, so that a click counts as one that moved the cursor."""
        place = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
        return self._focus.window_at(place.x, place.y) or self._focus.window()


_numbers = count(1)
_naming = Lock()  # or two threads could give one new window two numbers


@lru_cache(maxsize=256)
def _number(_window) -> int:
    """The same number for the same window. macOS has no public identity for it."""
    return next(_numbers)


def _identity(pid: int, window) -> str:
    """Never empty, so a phrase is always tied to what was focused."""
    with _naming:
        return f"{pid}:{_number(window) if window is not None else 0}"


def _is_terminal(pid: int) -> bool:
    app = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    return app is not None and app.bundleIdentifier() in _TERMINALS


def _pid(element) -> int:
    return AXUIElementGetPid(element, None)[1]


def _attribute(element, name: str):
    error, value = AXUIElementCopyAttributeValue(element, name, None)
    return None if error else value
