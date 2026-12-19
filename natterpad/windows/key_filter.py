"""Decides what each physical key event means. Holds no Win32 calls, so it can be tested anywhere."""
from collections.abc import Callable

from ..desktop.actions import Action
from ..settings import NO_KEY

_CODES = {"Pause": 0x13, "ScrollLock": 0x91, "Insert": 0x2D, NO_KEY: None,
          **{f"F{number}": 0x6F + number for number in range(1, 25)}}
VK_TAB = 0x09
VK_RETURN = 0x0D
VK_ESCAPE = 0x1B
# Shift, Ctrl, Alt and the Windows keys, also as their left and right versions.
_MODIFIERS = frozenset({0x10, 0x11, 0x12, 0x5B, 0x5C, *range(0xA0, 0xA6)})
# Mute, volume and media playback, which never change the text.
_MEDIA = frozenset(range(0xAD, 0xB4))
# Windows repeats a held key within a second. A later key-down is a new press whose
# release was missed, for example while an administrator's window had the focus.
_REPEAT_MS = 1500


class _HeldKey:
    def __init__(self) -> None:
        self.held = False
        self._last_down = 0

    def surely_up(self, time_ms: int) -> bool:
        """Let go of, or not seen for so long that its release was missed."""
        return not self.held or (time_ms - self._last_down) % 2**32 >= _REPEAT_MS

    def down(self, time_ms: int) -> bool:
        """True for a new press, False for an auto-repeat."""
        repeat = self.held and (time_ms - self._last_down) % 2**32 < _REPEAT_MS
        self.held = True
        self._last_down = time_ms
        return not repeat


class KeyFilter:
    """One key is push-to-talk and one deletes a word. Enter is kept while holds_enter() says so, because
    a phrase may still be on its way. Other keys are only noted."""

    def __init__(self, emit: Callable[[Action], None], talk_key: str, cancel_key: str,
                 holds_enter: Callable[[], bool]) -> None:
        self._emit = emit
        self._holds_enter = holds_enter
        self._enter = _HeldKey()
        self._keeping_enter = False
        self.use(talk_key, cancel_key)
        self._talk_code, self._cancel_code = self._wanted
        self._talk = _HeldKey()
        self._cancel = _HeldKey()

    def use(self, talk_key: str, cancel_key: str) -> None:
        """Change the keys, as soon as neither of the old ones is held."""
        self._wanted = _CODES[talk_key], _CODES[cancel_key]

    def handle(self, vk: int, down: bool, time_ms: int, alt: bool = False, win: bool = False,
               shift_or_ctrl: bool = False) -> bool:
        """Returns True when the event must not reach the focused window."""
        if self._wanted != (self._talk_code, self._cancel_code) \
                and self._talk.surely_up(time_ms) and self._cancel.surely_up(time_ms):
            self._talk_code, self._cancel_code = self._wanted
            self._talk, self._cancel = _HeldKey(), _HeldKey()
        if vk == self._talk_code:
            self._handle_talk(down, time_ms)
            return True
        if vk == self._cancel_code:
            if not down:
                self._cancel.held = False
            elif self._cancel.down(time_ms):
                self._emit(Action.CANCEL)
            return True
        if vk == VK_RETURN and self._keeps_enter(down, time_ms, alt or win or shift_or_ctrl):
            return True
        switches_window = win or (alt and vk in (VK_TAB, VK_ESCAPE))
        if down and not switches_window and vk not in _MODIFIERS | _MEDIA:
            self._emit(Action.OTHER)
        return False

    def _keeps_enter(self, down: bool, time_ms: int, with_modifier: bool) -> bool:
        """Repeats and the release go the same way as the press."""
        if not down:
            was_held, self._enter.held = self._enter.held, False
            return was_held and self._keeping_enter
        if self._enter.down(time_ms):
            self._keeping_enter = not with_modifier and self._holds_enter()
            if self._keeping_enter:
                self._emit(Action.CONFIRM)
        return self._keeping_enter

    def _handle_talk(self, down: bool, time_ms: int) -> None:
        was_held = self._talk.held
        if down:
            if self._talk.down(time_ms):
                if was_held:
                    self._emit(Action.RELEASE)
                self._emit(Action.PRESS)
            else:
                self._emit(Action.STILL_HELD)
        elif was_held:
            self._talk.held = False
            self._emit(Action.RELEASE)
