"""Grabs the AU05 keyboard node, turns the mic key (Super+H) into push-to-talk
callbacks and passes every other key through unchanged."""
from collections.abc import Callable

from evdev import InputDevice, UInput, list_devices
from evdev import ecodes as e

from .config import KEYBOARD_NAME, PRODUCT_ID, VENDOR_ID


def find_keyboard() -> InputDevice | None:
    for path in list_devices():
        dev = InputDevice(path)
        if (dev.info.vendor, dev.info.product, dev.name) == (VENDOR_ID, PRODUCT_ID, KEYBOARD_NAME):
            return dev
        dev.close()
    return None


class Keypad:
    def __init__(self, dev: InputDevice, on_press: Callable[[], None],
                 on_release: Callable[[], None]) -> None:
        self._dev = dev
        self._on_press = on_press
        self._on_release = on_release
        self._meta = False
        self._passthrough = UInput.from_device(dev, name="vibekey-passthrough")
        dev.grab()

    def run(self) -> None:
        """Blocks until the device disappears (raises OSError)."""
        for ev in self._dev.read_loop():
            if ev.type == e.EV_KEY and ev.code == e.KEY_LEFTMETA:
                self._meta = ev.value != 0
            elif ev.type == e.EV_KEY and ev.code == e.KEY_H and self._meta:
                if ev.value == 1:
                    self._on_press()
                elif ev.value == 0:
                    self._on_release()
            else:
                self._passthrough.write_event(ev)

    def close(self) -> None:
        for closer in (self._dev.ungrab, self._dev.close, self._passthrough.close):
            try:
                closer()
            except OSError:
                pass
