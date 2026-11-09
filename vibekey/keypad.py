"""Grabs the AU05 keyboard node, turns the mic key (Super+H) into push-to-talk
callbacks and passes every other key through unchanged."""
import logging
from collections.abc import Callable

from evdev import InputDevice, UInput, list_devices
from evdev import ecodes as e

from .config import KEYBOARD_NAME, PRODUCT_ID, VENDOR_ID

log = logging.getLogger(__name__)


def find_keyboard() -> InputDevice | None:
    for path in list_devices():
        try:
            dev = InputDevice(path)
        except OSError:
            continue
        if (dev.info.vendor, dev.info.product, dev.name) == (VENDOR_ID, PRODUCT_ID, KEYBOARD_NAME):
            return dev
        dev.close()
    return None


def _safe(callback: Callable[[], None]) -> None:
    try:
        callback()
    except Exception:
        log.exception("push-to-talk callback failed")


class Keypad:
    def __init__(self, dev: InputDevice, passthrough: UInput,
                 on_press: Callable[[], None], on_release: Callable[[], None]) -> None:
        self._dev = dev
        self._out = passthrough
        self._on_press = on_press
        self._on_release = on_release
        self._meta = False
        self._ptt = False
        self._held: set[int] = set()
        dev.grab()

    def run(self) -> None:
        """Blocks until the device disappears (raises OSError)."""
        for ev in self._dev.read_loop():
            if ev.type == e.EV_KEY and self._handle_ptt(ev.code, ev.value):
                continue
            if ev.type == e.EV_KEY:
                (self._held.add if ev.value else self._held.discard)(ev.code)
            self._out.write_event(ev)

    def _handle_ptt(self, code: int, value: int) -> bool:
        """Returns True if the key event belongs to the mic key and was consumed."""
        if code == e.KEY_LEFTMETA:
            self._meta = value != 0
            if not self._meta and self._ptt:
                self._end_ptt()
            return True
        if code != e.KEY_H or not (self._meta or self._ptt):
            return False
        if value == 1 and not self._ptt:
            self._ptt = True
            _safe(self._on_press)
        elif value == 0 and self._ptt:
            self._end_ptt()
        return True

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
