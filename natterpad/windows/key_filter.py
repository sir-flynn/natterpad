"""Decides what each physical key event means. Holds no Win32 calls, so it can be tested anywhere."""
import threading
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


class _TalkKey:
    """Push-to-talk. A press that isn't ours belongs to the window, and so do its repeats and its release."""

    def __init__(self, emit: Callable[[Action], None], press: Action, still_held: Action, release: Action) -> None:
        self._emit = emit
        self._press, self._still_held, self._release = press, still_held, release
        self._key = _HeldKey()
        self._ours = True

    def surely_up(self, time_ms: int) -> bool:
        return self._key.surely_up(time_ms)

    def held(self) -> bool:
        return self._key.held

    def handle(self, down: bool, time_ms: int, ours: bool = True) -> bool:
        """Returns True when the event must not reach the focused window."""
        talking = self._key.held and self._ours
        if not down:
            passed_on = self._key.held and not self._ours
            self._key.held = False
            if talking:
                self._emit(self._release)
            return not passed_on
        if self._key.down(time_ms):
            if talking:
                self._emit(self._release)
            self._ours = ours
            if ours:
                self._emit(self._press)
        elif talking:
            self._emit(self._still_held)
        return self._ours


class KeyFilter:
    """One key is push-to-talk with the keypad's microphone, one is the same with the computer's own, and one
    deletes a word. Enter is kept while holds_enter() says so, because a phrase may still be on its way. Other
    keys are only noted."""

    def __init__(self, emit: Callable[[Action], None], talk_key: str, cancel_key: str,
                 holds_enter: Callable[[], bool], keyboard_key: str = NO_KEY) -> None:
        self._emit = emit
        self._holds_enter = holds_enter
        self._enter = _HeldKey()
        self._keeping_enter = False
        self._lock = threading.Lock()  # the hook and the direct watch may both report a key
        self.use(talk_key, cancel_key, keyboard_key)
        self._take_wanted()

    def use(self, talk_key: str, cancel_key: str, keyboard_key: str = NO_KEY) -> None:
        """Change the keys, as soon as none of the old ones is held."""
        with self._lock:
            self._wanted = _CODES[talk_key], _CODES[cancel_key], _CODES[keyboard_key]

    def codes(self) -> tuple[int | None, int | None, int | None]:
        """The talk key, the cancel key and the keyboard key, as Windows numbers them."""
        with self._lock:
            return self._codes

    def keypad_codes(self) -> tuple[int | None, int | None]:
        """The talk key and the cancel key. The keyboard key is not included."""
        talk, cancel, _keyboard = self.codes()
        return talk, cancel

    def held(self, vk: int) -> bool:
        """Whether the talk or cancel key is thought to be down."""
        with self._lock:
            if vk == self._talk_code:
                return self._talk.held()
            if vk == self._cancel_code:
                return self._cancel.held
            return False

    def _take_wanted(self) -> None:
        self._codes = self._talk_code, self._cancel_code, self._keyboard_code = self._wanted
        self._talk = _TalkKey(self._emit, Action.PRESS, Action.STILL_HELD, Action.RELEASE)
        self._keyboard = _TalkKey(self._emit, Action.KEYBOARD_PRESS, Action.KEYBOARD_STILL_HELD,
                                  Action.KEYBOARD_RELEASE)
        self._cancel = _HeldKey()

    def handle(self, vk: int, down: bool, time_ms: int, alt: bool = False, win: bool = False,
               shift_or_ctrl: bool = False, faked: bool = False) -> bool:
        """Returns True when the event must not reach the focused window. faked means that a program sent it."""
        with self._lock:
            return self._handle(vk, down, time_ms, alt, win, shift_or_ctrl, faked)

    def _handle(self, vk: int, down: bool, time_ms: int, alt: bool, win: bool,
                shift_or_ctrl: bool, faked: bool) -> bool:
        if self._wanted != self._codes \
                and all(key.surely_up(time_ms) for key in (self._talk, self._cancel, self._keyboard)):
            self._take_wanted()
        with_modifier = alt or win or shift_or_ctrl
        if vk == self._talk_code:
            return self._talk.handle(down, time_ms)
        if vk == self._keyboard_code and not faked \
                and self._keyboard.handle(down, time_ms, ours=not with_modifier):
            return True  # with a modifier it is a shortcut, such as Alt+F4
        if vk == self._cancel_code:
            if not down:
                was_held, self._cancel.held = self._cancel.held, False
                if was_held:
                    self._emit(Action.CANCEL_RELEASE)
            elif self._cancel.down(time_ms):
                self._emit(Action.CANCEL)
            return True
        if vk == VK_RETURN and self._keeps_enter(down, time_ms, with_modifier):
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
