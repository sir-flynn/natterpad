"""Watches the keyboard with a low-level hook and swallows the talk and cancel keys, and an early Enter.

Every key press on the computer waits for the callback, so it only classifies the
event. Windows silently removes a hook that is too slow, so it is renewed now and then.
The talk and cancel keys are also watched directly, so a missed hook cannot hide them.
If that watch sees a press or release the hook did not deliver, the hook is put back at once.

Keys sent by other programs count for the keypad's keys, as Ulanzi Studio may send those itself while it is open. They
never count for the key that uses another microphone, so that no other program can start it.
"""
import ctypes
import logging
import sys
import threading
from ctypes import wintypes

from .key_filter import KeyFilter
from .key_poll import HOOK_RENEW_MS, HookKeeper, KeyPoll
from .winapi import (
    HOOKPROC, KBDLLHOOKSTRUCT, LLKHF_ALTDOWN, LLKHF_INJECTED, OWN_KEYS,
    THREAD_PRIORITY_TIME_CRITICAL, WH_KEYBOARD_LL, WM_APP, WM_KEYUP, WM_SYSKEYUP, WM_TIMER, kernel32, user32,
)

log = logging.getLogger(__name__)

_SWITCH_SECONDS = 0.0005  # the callback waits up to this long for busy Python threads, not 5 ms
_WINDOWS_KEYS = (0x5B, 0x5C)
_SHIFT_AND_CTRL = (0x10, 0x11)
_DOWN = 0x8000


class KeyboardHook:
    def __init__(self, keys: KeyFilter, takes_faked: bool = False) -> None:
        """takes_faked is for tests, which can't press a real key. Natterpad itself has no way to turn it on."""
        self._keys = keys
        self._takes_faked = takes_faked
        self._callback = HOOKPROC(self._on_event)  # kept so it is not garbage collected
        self._hook = None
        self._error: OSError | None = None
        self._ready = threading.Event()
        self._own: set[int] = set()  # keys that Natterpad itself sent
        self._own_lock = threading.Lock()
        self._thread = 0
        self._keeper = HookKeeper(self._install)

    def start(self) -> None:
        """Returns once keys are being watched. Raises OSError if Windows refuses."""
        sys.setswitchinterval(_SWITCH_SECONDS)
        threading.Thread(target=self._run, name="keyboard-hook", daemon=True).start()
        self._ready.wait()
        if self._error:
            raise self._error
        threading.Thread(target=self._poll, name="key-poll", daemon=True).start()

    def _poll(self) -> None:
        KeyPoll(self._keys, self._down, kernel32.GetTickCount, self._own_key, self._missed).run()

    def _down(self, vk: int) -> bool:
        return bool(user32.GetAsyncKeyState(vk) & _DOWN)

    def _own_key(self, vk: int) -> bool:
        with self._own_lock:
            return vk in self._own

    def _missed(self) -> None:
        """Ask the hook thread to put the hook back. That thread owns the hook."""
        if not user32.PostThreadMessageW(self._thread, WM_APP, 0, 0):
            log.warning("could not ask to reinstall the keyboard hook")

    def _run(self) -> None:
        self._thread = kernel32.GetCurrentThreadId()
        kernel32.SetThreadPriority(kernel32.GetCurrentThread(), THREAD_PRIORITY_TIME_CRITICAL)
        try:
            self._keeper.install()
        except OSError as err:
            self._error = err
            return
        finally:
            self._ready.set()
        user32.SetTimer(None, 0, HOOK_RENEW_MS, None)
        message = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == WM_TIMER:
                try:
                    self._keeper.install()
                except OSError:
                    log.exception("could not renew the keyboard hook")
            elif message.message == WM_APP:
                try:
                    self._keeper.missed()
                except OSError:
                    log.exception("could not reinstall the keyboard hook")

    def _install(self) -> None:
        hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._callback, kernel32.GetModuleHandleW(None), 0)
        if not hook:
            raise ctypes.WinError(ctypes.get_last_error())
        if self._hook and not user32.UnhookWindowsHookEx(self._hook):
            log.warning("the keyboard hook had stopped; watching keys again")
        self._hook = hook

    def _on_event(self, code: int, message: int, address: int) -> int:
        if code == 0:
            event = ctypes.cast(address, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
            down = message not in (WM_KEYUP, WM_SYSKEYUP)
            if event.dwExtraInfo == OWN_KEYS:
                self._note_own(event.vkCode, down)
            elif self._keys.handle(
                event.vkCode, down, event.time,
                alt=bool(event.flags & LLKHF_ALTDOWN), win=any(map(user32.GetAsyncKeyState, _WINDOWS_KEYS)),
                shift_or_ctrl=any(user32.GetAsyncKeyState(key) & _DOWN for key in _SHIFT_AND_CTRL),
                faked=bool(event.flags & LLKHF_INJECTED) and not self._takes_faked,
            ):
                return 1
        return user32.CallNextHookEx(None, code, message, address)

    def _note_own(self, vk: int, down: bool) -> None:
        """Keep the direct watch from treating Natterpad's own keys as a press."""
        with self._own_lock:
            if down:
                self._own.add(vk)
            else:
                self._own.discard(vk)
