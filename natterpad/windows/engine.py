"""The Windows app's keys, microphone, speech model and typing."""
import queue
import time
from collections.abc import Callable
from functools import partial

from ..battery import ask
from ..battery_monitor import BatteryMonitor
from ..desktop.actions import Action
from ..desktop.engine import Engine
from ..desktop.microphone import Microphone
from ..desktop.model import Loaded, Report
from ..dictation import Dictation
from ..lights import LightSetter
from ..milestones import Milestones
from ..popup_session import PopupDictation
from ..sessions import Sessions
from ..settings import keyboard_key, keys
from ..talk_keys import TalkKey
from ..talk_light import TalkLight
from .dial import Dial
from .focus import MousePointer, WindowsFocus
from .key_filter import KeyFilter
from .keyboard_hook import KeyboardHook
from .keypad_link import exchange
from .microphone import WASAPI
from .model import load_model
from .popup import LayeredPopup
from .tray import Tray
from .typer import Typer
from .winapi import user32

_DIAL_WAIT = 0.1  # later, the cursor could be somewhere else
_LOST_RELEASE_SECONDS = 1.5  # Windows repeats a held key more often than this
_DOWN = 0x8000


class WindowsEngine(Engine):
    def __init__(self, tray: Tray, on_fatal: Callable[[], None], on_sessions: Callable[[Sessions], None]) -> None:
        super().__init__(tray, Microphone(WASAPI), Typer(), WindowsFocus(), MousePointer(), on_fatal, on_sessions)
        self._press_window = ""
        self._seen_held = False
        self._show_battery = tray.show_battery
        self._talk_light = TalkLight(exchange, lambda: self._session.listening)

    def _load_model(self, report: Report) -> Loaded:
        return load_model(report)

    def _make_sessions(self, live: Dictation, jobs: queue.Queue, stale_seconds: float) -> Sessions:
        popup = LayeredPopup()
        self._battery = BatteryMonitor(partial(ask, exchange), lambda: self._session.busy, popup, self._show_battery)
        self._milestones = Milestones(lambda: self._session.busy or self._battery.warning, popup)
        return Sessions(live, PopupDictation(jobs, self._typer, self._focus, self._record, stale_seconds, popup))

    def _phrase_done(self) -> None:
        self._battery.phrase_done()
        self._milestones.phrase_done()

    def _start_keys(self, emit: Callable[[Action], None]) -> None:
        self._battery.start()
        self._milestones.start()
        LightSetter(exchange, lambda: self._session.busy).start()
        self._talk_light.start()
        self._keys = KeyFilter(emit, *keys(), self._session.holds_enter, keyboard_key())
        KeyboardHook(self._keys).start()
        Dial(lambda send: self._session.between_keys(send, _DIAL_WAIT)).start()

    def _act(self, action: Action) -> None:
        super()._act(action)
        if action is Action.PRESS and self._talk_keys.used is TalkKey.KEYPAD:
            self._talk_light.pressed()

    def _change_keys(self) -> None:
        self._keys.use(*keys(), keyboard_key())

    def _before_press(self) -> None:
        self._press_window = self._focus.window()
        self._seen_held = False

    def _release_missed(self) -> bool:
        """The lock screen, permission prompts and administrators' windows hide keys from the hook."""
        if vk := self._held_vk():
            held = bool(user32.GetAsyncKeyState(vk) & _DOWN)
            missed = self._seen_held and not held
            self._seen_held = held
            if missed:
                return True
        unseen = time.monotonic() - self._held_at > _LOST_RELEASE_SECONDS
        return unseen and self._focus.window() != self._press_window

    def _held_vk(self) -> int | None:
        talk, _cancel, keyboard = self._keys.codes()
        return keyboard if self._talk_keys.used is TalkKey.KEYBOARD else talk
