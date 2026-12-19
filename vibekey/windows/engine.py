"""Connects the keys, microphone, speech model and typing, and shows the state in the tray."""
import logging
import queue
import threading
import time
from collections.abc import Callable

from ..battery_monitor import BatteryMonitor
from ..config import STALE_SECONDS
from ..dictation import Dictation
from ..popup_session import PopupDictation
from ..recording import Recording
from ..settings import get, keys
from ..transcriber import Transcriber
from ..worker import dictation_worker
from .battery import ask
from .focus import WindowsFocus
from .key_filter import Action, KeyFilter
from .keyboard_hook import KeyboardHook
from .microphone import Microphone
from .model import load_model
from .phrase_watch import PhraseWatch
from .popup import LayeredPopup
from .tray import Look, Tray
from .typer import Typer

log = logging.getLogger(__name__)

_LOST_RELEASE_SECONDS = 1.5  # Windows repeats a held key more often than this


class Engine:
    def __init__(self, tray: Tray, on_fatal: Callable[[], None]) -> None:
        self._tray = tray
        self._on_fatal = on_fatal
        self._actions: queue.Queue[Action] = queue.Queue()
        self._microphone = Microphone()
        self._downloading = False
        self._typer = Typer()
        self._focus = WindowsFocus()
        self._press_window = ""
        self._held_at = 0.0

    def run(self) -> None:
        """Blocks for ever, acting on keys. Errors while starting are shown in the tray."""
        try:
            self._start()
        except Exception:
            log.exception("could not start")
            self._tray.show(Look.PROBLEM, "Could not start. See the log, then restart.", notify=True)
            return
        while True:
            action = self._actions.get()
            try:
                self._act(action)
            except Exception:
                log.exception("key action failed")

    def _start(self) -> None:
        self._microphone.prepare()
        self._tray.show(Look.BUSY, "Loading the speech model")
        model, gpu_failed = load_model(self._show_download)
        jobs: queue.Queue = queue.Queue()
        popup = LayeredPopup()
        self._session = self._make_session(jobs, popup, STALE_SECONDS[model.model.device])
        battery = BatteryMonitor(ask, lambda: self._session.busy, popup, self._tray.show_battery)
        self._watch = PhraseWatch(lambda: self._session.busy, self._clicked, self._check_recording)
        threading.Thread(target=dictation_worker, name="dictation", daemon=True,
                         args=(jobs, Transcriber(model), self._session, self._on_fatal,
                               battery.phrase_done)).start()
        battery.start()
        KeyboardHook(KeyFilter(self._actions.put, *keys())).start()
        self._ready_text = f"Ready on the {'GPU' if model.model.device == 'cuda' else 'CPU'}"
        if gpu_failed:
            self._ready_text += ". The GPU didn't work, see the log"
        log.info("dictation ready")
        self._tray.show(Look.READY, self._ready_text, notify=True)

    def _make_session(self, jobs: queue.Queue, popup: LayeredPopup, stale_seconds: float) -> Dictation:
        if get("display") == "popup":
            return PopupDictation(jobs, self._typer, self._focus, self._record, stale_seconds, popup)
        return Dictation(jobs, self._typer, self._focus, self._record, stale_seconds)

    def _act(self, action: Action) -> None:
        match action:
            case Action.PRESS:
                self._press_window = self._focus.window()
                self._session.press()
                self._held_at = time.monotonic()
                self._watch.wake()
            case Action.STILL_HELD:
                self._held_at = time.monotonic()
            case Action.RELEASE:
                self._release()
            case Action.CANCEL:
                self._session.cancel()
            case Action.OTHER:
                self._disturb()

    def _record(self) -> Recording | None:
        recording = self._microphone.start_recording()
        if recording:
            self._tray.show(Look.LISTENING, "Listening")
        else:
            self._tray.show(Look.PROBLEM, "AU05 microphone not available", notify=True)
        return recording

    def _release(self) -> None:
        self._session.release()
        self._tray.finish_listening(self._ready_text)

    def _clicked(self) -> None:
        self._disturb(add_space=not self._focus.clicks_move_cursor())

    def _disturb(self, add_space: bool = False) -> None:
        self._session.disturb(add_space)
        self._typer.forget()

    def _check_recording(self) -> None:
        """Stop when the dongle is gone, or when the key was let go where the hook could not see it.

        The lock screen, permission prompts and administrators' windows hide keys from the hook.
        """
        unseen = time.monotonic() - self._held_at > _LOST_RELEASE_SECONDS
        if self._microphone.silent() or (unseen and self._focus.window() != self._press_window):
            self._release()

    def _show_download(self, what: str, done: int, total: int) -> None:
        if not self._downloading:
            self._downloading = True
            self._tray.show(Look.BUSY, "Downloading. Point at the icon for progress.", notify=True)
        self._tray.show_progress(f"Downloading {what}: {100 * done // total}% of {total / 1e9:.1f} GB")
