"""Takes the talk keys and the cancel key from every app, as global hot keys.

An event tap that swallows keys would see everything the user types, and macOS can freeze
the keyboard and mouse when such a tap loses its permission. With hot keys, macOS passes
on only these keys, even while a password field hides the keyboard from taps.
"""
import ctypes
from collections.abc import Callable

from ..desktop.actions import Action
from ..desktop.engine import StartError
from ..settings import NO_KEY
from . import carbon
from .key_codes import CODES

_SIGNATURE = int.from_bytes(b"VbKy")
_TALK, _CANCEL, _KEYBOARD = 1, 2, 3
_ACTIONS = {(_TALK, carbon.HOT_KEY_PRESSED): Action.PRESS, (_TALK, carbon.HOT_KEY_RELEASED): Action.RELEASE,
            (_CANCEL, carbon.HOT_KEY_PRESSED): Action.CANCEL,
            (_KEYBOARD, carbon.HOT_KEY_PRESSED): Action.KEYBOARD_PRESS,
            (_KEYBOARD, carbon.HOT_KEY_RELEASED): Action.KEYBOARD_RELEASE}


class HotKeys:
    def __init__(self, emit: Callable[[Action], None], talk_key: str, cancel_key: str,
                 keyboard_key: str = NO_KEY) -> None:
        self._emit = emit
        self._keys = {_TALK: talk_key, _CANCEL: cancel_key, _KEYBOARD: keyboard_key}
        self._handler = carbon.EventHandler(self._on_event)  # kept so it is not garbage collected
        self._installed = ctypes.c_void_p()
        self._registered: list[ctypes.c_void_p] = []

    def register(self) -> None:
        """Call on the main thread, whose event loop then delivers the keys."""
        target = carbon.get_event_dispatcher_target()
        kinds = (carbon.EventTypeSpec * 2)(*(carbon.EventTypeSpec(carbon.KEYBOARD_EVENTS, kind) for kind in
                                             (carbon.HOT_KEY_PRESSED, carbon.HOT_KEY_RELEASED)))
        status = carbon.install_event_handler(target, self._handler, len(kinds), kinds, None,
                                              ctypes.byref(self._installed))
        if status:
            raise OSError(f"cannot listen for hot keys (error {status})")
        for number, key in self._keys.items():
            if CODES[key] is None:
                continue
            registered = ctypes.c_void_p()
            status = carbon.register_event_hot_key(CODES[key], 0, carbon.HotKeyID(_SIGNATURE, number), target,
                                                   carbon.EXCLUSIVE, ctypes.byref(registered))
            if status:
                self.unregister()
                raise StartError(f"Another app is using {key}. Quit it, or choose another key in Settings.")
            self._registered.append(registered)

    def replace(self, old: "HotKeys") -> None:
        """Take over from the old keys, which stay if these can't be had. Call on the main thread."""
        old.unregister()
        try:
            self.register()
        except (StartError, OSError):
            old.register()
            raise

    def unregister(self) -> None:
        """Give the keys back to other apps. Call on the main thread."""
        while self._registered:
            carbon.unregister_event_hot_key(self._registered.pop())
        carbon.remove_event_handler(self._installed)

    def _on_event(self, _call: int, event: int, _data: int) -> int:
        key = carbon.HotKeyID()
        carbon.get_event_parameter(event, carbon.DIRECT_OBJECT, carbon.TYPE_HOT_KEY_ID, None,
                                   ctypes.sizeof(key), None, ctypes.byref(key))
        action = _ACTIONS.get((key.id, carbon.get_event_kind(event)))
        if action:
            self._emit(action)
        return 0
