"""Connects the keys, microphone, speech model and typing, and shows the state in the tray."""
import logging
import queue
import threading
from collections.abc import Callable

from ..config import STALE_SECONDS
from ..dictation import Dictation
from ..recording import Recording
from ..transcriber import Transcriber
from ..worker import dictation_worker
from .key_filter import Action, KeyFilter
from .keyboard_hook import KeyboardHook
from .microphone import Microphone
from .model import load_model
from .phrase_watch import PhraseWatch
from .tray import Colour, Tray
from .typer import Typer
from .window import focused_window

log = logging.getLogger(__name__)


class Engine:
    def __init__(self, tray: Tray, on_fatal: Callable[[], None]) -> None:
        self._tray = tray
        self._on_fatal = on_fatal
        self._actions: queue.Queue[tuple[Action, str]] = queue.Queue()
        self._microphone = Microphone()
        self._downloading = False
        self._typer = Typer()

    def run(self) -> None:
        """Blocks for ever, acting on keys. Errors while starting are shown in the tray."""
        try:
            self._start()
        except Exception:
            log.exception("could not start")
            self._tray.show(Colour.PROBLEM, "Could not start. See the log, then restart.", notify=True)
            return
        while True:
            action, window = self._actions.get()
            try:
                self._act(action, window)
            except Exception:
                log.exception("key action failed")

    def _start(self) -> None:
        self._tray.show(Colour.BUSY, "Loading the speech model")
        model = load_model(self._show_download)
        jobs: queue.Queue = queue.Queue()
        self._session = Dictation(jobs, self._typer, self._record, focused_window,
                                  STALE_SECONDS[model.model.device])
        self._watch = PhraseWatch(lambda: self._session.busy, self._disturb, self._stop_if_silent)
        threading.Thread(target=dictation_worker, name="dictation", daemon=True,
                         args=(jobs, Transcriber(model), self._session, self._on_fatal)).start()
        KeyboardHook(KeyFilter(self._note_key)).start()
        self._ready_text = f"Ready on the {'GPU' if model.model.device == 'cuda' else 'CPU'}"
        log.info("dictation ready")
        self._tray.show(Colour.READY, self._ready_text, notify=True)

    def _note_key(self, action: Action) -> None:
        """Runs inside the keyboard hook, so it must be quick."""
        self._actions.put((action, focused_window()))

    def _act(self, action: Action, window: str) -> None:
        match action:
            case Action.PRESS:
                self._session.press()
                self._watch.wake()
            case Action.RELEASE:
                self._release()
            case Action.CANCEL:
                self._session.cancel()
            case Action.OTHER:
                self._disturb(window)

    def _record(self) -> Recording | None:
        recording = self._microphone.start_recording()
        if recording:
            self._tray.show(Colour.LISTENING, "Listening")
        else:
            self._tray.show(Colour.PROBLEM, "AU05 microphone not available", notify=True)
        return recording

    def _release(self) -> None:
        self._session.release()
        self._tray.finish_listening(self._ready_text)

    def _disturb(self, window: str) -> None:
        self._session.disturb(window)
        self._typer.forget()

    def _stop_if_silent(self) -> None:
        if self._microphone.silent():
            self._release()

    def _show_download(self, what: str, done: int, total: int) -> None:
        self._tray.show(Colour.BUSY, f"Downloading {what}: {100 * done // total}% of {total / 1e9:.1f} GB",
                        notify=not self._downloading)
        self._downloading = True
