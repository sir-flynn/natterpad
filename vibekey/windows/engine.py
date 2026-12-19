"""The Windows app's keys, microphone, speech model and typing."""
import time
from collections.abc import Callable

from ..desktop.actions import Action
from ..desktop.engine import Engine
from ..desktop.look import Status
from ..desktop.microphone import Microphone
from ..desktop.model import Loaded, Report
from ..settings import keys
from .focus import MousePointer, WindowsFocus
from .key_filter import KeyFilter
from .keyboard_hook import KeyboardHook
from .microphone import WASAPI
from .model import load_model
from .typer import Typer

_LOST_RELEASE_SECONDS = 1.5  # Windows repeats a held key more often than this


class WindowsEngine(Engine):
    def __init__(self, status: Status, on_fatal: Callable[[], None]) -> None:
        super().__init__(status, Microphone(WASAPI), Typer(), WindowsFocus(), MousePointer(), on_fatal)
        self._press_window = ""

    def _load_model(self, report: Report) -> Loaded:
        return load_model(report)

    def _start_keys(self, emit: Callable[[Action], None]) -> None:
        KeyboardHook(KeyFilter(emit, *keys())).start()

    def _before_press(self) -> None:
        self._press_window = self._focus.window()

    def _release_missed(self) -> bool:
        """The lock screen, permission prompts and administrators' windows hide keys from the hook."""
        unseen = time.monotonic() - self._held_at > _LOST_RELEASE_SECONDS
        return unseen and self._focus.window() != self._press_window
