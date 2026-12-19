"""Notes that some other key was pressed, so a correction never edits text the user has moved on from.

The event tap only listens. It cannot delay, change or block a key.
"""
import logging
import threading
from collections.abc import Callable

import Quartz

from .key_codes import leaves_text_alone

log = logging.getLogger(__name__)

_DISABLED = (Quartz.kCGEventTapDisabledByTimeout, Quartz.kCGEventTapDisabledByUserInput)


class OtherKeys:
    def __init__(self, on_key: Callable[[], None], own_codes: set[int | None]) -> None:
        self._on_key = on_key
        self._own_codes = own_codes  # these arrive as hot keys
        self._tap = None

    def ensure_running(self) -> bool:
        """Start, or start again after macOS has stopped it. False if macOS refuses."""
        if self._tap is not None:
            if Quartz.CGEventTapIsEnabled(self._tap):
                return True
            Quartz.CFMachPortInvalidate(self._tap)  # which also ends its thread
        self._tap = Quartz.CGEventTapCreate(
            Quartz.kCGHIDEventTap,  # before the place where our own typing enters
            Quartz.kCGHeadInsertEventTap, Quartz.kCGEventTapOptionListenOnly,
            Quartz.CGEventMaskBit(Quartz.kCGEventKeyDown), self._on_event, None)
        if self._tap is None:
            log.warning("macOS does not allow watching for other keys")
            return False
        threading.Thread(target=self._run, args=(self._tap,), name="other-keys", daemon=True).start()
        return True

    @staticmethod
    def _run(tap) -> None:
        source = Quartz.CFMachPortCreateRunLoopSource(None, tap, 0)
        Quartz.CFRunLoopAddSource(Quartz.CFRunLoopGetCurrent(), source, Quartz.kCFRunLoopDefaultMode)
        Quartz.CFRunLoopRun()

    def _on_event(self, _proxy, kind: int, event, _data):
        if kind in _DISABLED:
            if Quartz.CGPreflightListenEventAccess():
                Quartz.CGEventTapEnable(self._tap, True)
            self._on_key()  # one may have been missed
            return event
        code = Quartz.CGEventGetIntegerValueField(event, Quartz.kCGKeyboardEventKeycode)
        flags = Quartz.CGEventGetFlags(event)
        if code not in self._own_codes and not leaves_text_alone(
                code, bool(flags & Quartz.kCGEventFlagMaskCommand), bool(flags & Quartz.kCGEventFlagMaskControl)):
            self._on_key()
        return event
