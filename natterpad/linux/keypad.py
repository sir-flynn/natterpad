"""Grabs the AU05 keyboard node. One key is push-to-talk and one deletes a word. Enter waits for
words that are still to be typed, the dial can move by whole words, and every other key is passed
through unchanged."""
import logging
from collections.abc import Callable
from functools import partial

from evdev import InputDevice, UInput, list_devices
from evdev import ecodes as e

from ..settings import NO_KEY, get, keys
from ..trail import Move

log = logging.getLogger(__name__)

_VENDOR_ID = 0xFFF1
_PRODUCT_ID = 0x00DD
_KEYBOARD_NAME = "AU05 AU05 Keyboard"
_ENTER = (e.KEY_ENTER, e.KEY_KPENTER)
_DIAL = {e.KEY_LEFT: Move.LEFT, e.KEY_RIGHT: Move.RIGHT}  # what turning it sends

_CODES = {"Pause": e.KEY_PAUSE, "ScrollLock": e.KEY_SCROLLLOCK, "Insert": e.KEY_INSERT,
          "Escape": e.KEY_ESC, "PrintScreen": e.KEY_SYSRQ, NO_KEY: None,
          **{f"F{number}": e.ecodes[f"KEY_F{number}"] for number in range(1, 25)}}


def find_keyboard() -> InputDevice | None:
    for path in list_devices():
        try:
            dev = InputDevice(path)
        except OSError:
            continue
        if (dev.info.vendor, dev.info.product, dev.name) == (_VENDOR_ID, _PRODUCT_ID, _KEYBOARD_NAME):
            return dev
        dev.close()
    return None


def _safe(callback: Callable[[], bool | None]) -> bool:
    """What the callback answers, or False if it fails."""
    try:
        return bool(callback())
    except Exception:
        log.exception("push-to-talk callback failed")
        return False


class Keypad:
    def __init__(self, dev: InputDevice, passthrough: UInput,
                 on_press: Callable[[], None], on_release: Callable[[], None],
                 on_cancel: Callable[[], None], on_other: Callable[..., None],
                 on_confirm: Callable[[], bool]) -> None:
        self._dev = dev
        self._out = passthrough
        self._on_press = on_press
        self._on_release = on_release
        self._on_cancel = on_cancel
        self._on_other = on_other  # takes send, which presses the key between typed ones, and what that does
        self._on_confirm = on_confirm  # True if Enter will be sent later
        self._talk: int | None = None
        self._cancel: int | None = None
        self._ptt = False
        self._cancelling = False
        self._confirming: int | None = None  # an Enter key whose press was kept back
        self._held: set[int] = set()
        self._replaced: int | None = None  # a key of the dial that was sent in another way
        dev.grab()

    def run(self) -> None:
        """Blocks until the device disappears (raises OSError)."""
        for ev in self._dev.read_loop():
            if ev.type == e.EV_KEY and self._handle_key(ev.code, ev.value):
                continue
            if ev.type == e.EV_KEY:
                if ev.value:
                    _safe(partial(self._on_other, move=Move.LETTER) if ev.code in _DIAL else self._on_other)
                (self._held.add if ev.value else self._held.discard)(ev.code)
            self._out.write_event(ev)

    def _handle_key(self, code: int, value: int) -> bool:
        """Returns True if this key is consumed and must not reach the focused window."""
        if code in self._held:
            return False  # its press was passed on, so its release must be too
        if not self._ptt and not self._cancelling:
            self._talk, self._cancel = (_CODES[key] for key in keys())
        if code == self._talk:
            if value == 1 and not self._ptt:
                self._ptt = True
                _safe(self._on_press)
            elif value == 0 and self._ptt:
                self._end_ptt()
            return True
        if code == self._cancel:
            self._cancelling = bool(value)
            if value == 1:
                _safe(self._on_cancel)
            return True
        if code == self._confirming:
            if value == 0:
                self._confirming = None
            return True
        if code == self._replaced and value == 0:
            self._replaced = None
            return True
        if value and not self._held and self._use_dial(code):
            self._replaced = code
            return True
        if code in _ENTER and value == 1 and not self._held and _safe(self._on_confirm):
            self._confirming = code
            return True
        return False

    def _use_dial(self, code: int) -> bool:
        """Send what turning or pressing the dial does as one whole click. False for any other key."""
        if code in _DIAL and get("dial") == "word":
            _safe(partial(self._on_other, send=partial(self._move_by_word, code), move=_DIAL[code]))
        elif code == e.KEY_BACKSPACE:
            _safe(partial(self._on_other, send=partial(self._click, code), move=Move.BACKSPACE))
        else:
            return False
        return True

    def _click(self, code: int) -> None:
        try:
            self._send(code, 1)
        finally:
            self._send(code, 0)

    def _move_by_word(self, arrow: int) -> None:
        try:
            for code, value in ((e.KEY_LEFTCTRL, 1), (arrow, 1), (arrow, 0)):
                self._send(code, value)
        finally:
            self._send(e.KEY_LEFTCTRL, 0)  # it must never stay down

    def _send(self, code: int, value: int) -> None:
        self._out.write(e.EV_KEY, code, value)
        self._out.syn()

    def _end_ptt(self) -> None:
        self._ptt = False
        _safe(self._on_release)

    def close(self) -> None:
        if self._ptt:
            self._end_ptt()
        for code in self._held:
            self._out.write(e.EV_KEY, code, 0)
        self._out.syn()
        for closer in (self._dev.ungrab, self._dev.close):
            try:
                closer()
            except OSError:
                pass
