"""Types text into the focused window with keyboard events, whatever the keyboard layout."""
import Quartz

from ..desktop.typer import RememberingTyper
from .focus import MacFocus
from .key_codes import DELETE, RETURN


class Typer(RememberingTyper):
    def __init__(self, focus: MacFocus) -> None:
        super().__init__(focus)
        self._source = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStatePrivate)
        Quartz.CGEventSourceSetLocalEventsSuppressionInterval(self._source, 0)  # never hold back the user's keys

    def _send_text(self, text: str) -> int:
        for char in text:  # one at a time, because some apps read only the first character of an event
            self._tap(0, char=char)
        return len(text)

    def _send_backspaces(self, count: int) -> None:
        for _ in range(count):
            self._tap(DELETE)

    def _send_delete_word(self) -> None:
        self._tap(DELETE, Quartz.kCGEventFlagMaskAlternate)

    def _send_new_line(self) -> bool:
        self._tap(RETURN, Quartz.kCGEventFlagMaskShift)
        return True

    def _send_enter(self) -> bool:
        self._tap(RETURN)
        return True

    def _tap(self, code: int, flags: int = 0, char: str = "") -> None:
        """The flags are always set, so a modifier the user is holding never turns this into a shortcut."""
        for down in (True, False):
            event = Quartz.CGEventCreateKeyboardEvent(self._source, code, down)
            Quartz.CGEventSetFlags(event, flags)
            if char:
                Quartz.CGEventKeyboardSetUnicodeString(event, len(char), char)
            Quartz.CGEventPost(Quartz.kCGSessionEventTap, event)
