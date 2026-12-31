"""Connects the keys, microphone, speech model and typing, and shows the state in the app's icon."""
import logging
import queue
import threading
import time
from abc import ABC, abstractmethod
from collections.abc import Callable

from faster_whisper import WhisperModel

from .. import consent, microphones
from ..config import STALE_SECONDS
from ..dictation import Dictation
from ..recording import Recording
from ..sessions import Sessions
from ..settings import KEY_SETTINGS, NO_KEY, keyboard_key
from ..settings_watch import MODEL_SETTINGS, values, watch
from ..suggestion_monitor import SuggestionMonitor
from ..talk_keys import TalkKey, TalkKeys
from ..tone import Voice
from ..transcriber import Transcriber
from ..usual_voice import OTHER_VOICE_FILE, VOICE_FILE
from ..version import VERSION
from ..worker import dictation_worker
from .actions import Action
from .look import Look, Status
from .microphone import Microphone
from .model import Loaded, Report
from .phrase_watch import PhraseWatch, Pointer, WatchedFocus
from .typer import RememberingTyper

log = logging.getLogger(__name__)

_ENTER_WAIT = 1.0
_KEYBOARD = (Action.KEYBOARD_PRESS, Action.KEYBOARD_STILL_HELD, Action.KEYBOARD_RELEASE, Action.KEYBOARD_OFF)
_LOGGED = {
    Action.PRESS: "the keypad's talk key went down",
    Action.RELEASE: "the keypad's talk key came up",
    Action.KEYBOARD_PRESS: "the keyboard's talk key went down",
    Action.KEYBOARD_RELEASE: "the keyboard's talk key came up",
}


class StartError(Exception):
    """A problem the user can put right. Its text is shown to them."""


def _ready_text(model: WhisperModel, gpu_failed: bool) -> str:
    text = f"Ready on the {'GPU' if model.model.device == 'cuda' else 'CPU'}"
    return text + ". The GPU didn't work, see the log" if gpu_failed else text


class Engine(ABC):
    """Each platform says how its keys are watched, and how a missed key release is noticed."""

    _WATCH_SECONDS = 0.01  # between looks at the mouse and microphone during a phrase

    def __init__(self, status: Status, microphone: Microphone, typer: RememberingTyper, focus: WatchedFocus,
                 pointer: Pointer, on_fatal: Callable[[], None], on_sessions: Callable[[Sessions], None]) -> None:
        self._status = status
        self._on_fatal = on_fatal
        self._on_sessions = on_sessions
        self._actions: queue.Queue[Action] = queue.Queue()
        self._microphone = microphone
        self._downloading = False
        self._typer = typer
        self._focus = focus
        self._pointer = pointer
        self._held_at = 0.0
        self._talk_keys = TalkKeys()
        microphones.provide(lambda: microphone.listed, lambda: self._actions.put(Action.LOOK))

    @abstractmethod
    def _load_model(self, report: Report) -> Loaded: ...

    @abstractmethod
    def _start_keys(self, emit: Callable[[Action], None]) -> None:
        """Returns once keys are being watched."""

    @abstractmethod
    def _change_keys(self) -> None:
        """Use the keys that are now in the settings. Called between phrases."""

    @abstractmethod
    def _release_missed(self) -> bool:
        """True when the key that started the phrase was let go where it could not be seen."""

    def _before_press(self) -> None:
        """Note anything that _release_missed needs."""

    def run(self) -> None:
        """Blocks for ever, acting on keys. Errors while starting are shown in the icon."""
        try:
            self._start()
        except StartError as err:
            log.error("could not start: %s", err)
            self._status.show(Look.PROBLEM, str(err), notify=True)
            return
        except Exception:
            log.exception("could not start")
            self._status.show(Look.PROBLEM, "Could not start. See the log, then restart.", notify=True)
            return
        while True:
            action = self._actions.get()
            try:
                self._act(action)
            except Exception:
                log.exception("key action failed")

    def _start(self) -> None:
        self._microphone.prepare()
        self._status.show(Look.BUSY, "Loading the speech model")
        loading = values(MODEL_SETTINGS)
        model, gpu_failed = self._load_model(self._show_download)
        jobs: queue.Queue = queue.Queue()
        stale_seconds = STALE_SECONDS[model.model.device]
        self._session = self._make_sessions(self._make_live(jobs, stale_seconds), jobs, stale_seconds)
        self._on_sessions(self._session)
        self._transcriber = Transcriber(model, Voice(VOICE_FILE), Voice(OTHER_VOICE_FILE))
        self._watch = PhraseWatch(lambda: self._session.busy, self._clicked, self._check_recording,
                                  self._release, self._focus, self._pointer, self._WATCH_SECONDS)
        threading.Thread(target=dictation_worker, name="dictation", daemon=True,
                         args=(jobs, self._transcriber, self._session, self._on_fatal,
                               self._phrase_done, self._show_room)).start()
        keys = values(KEY_SETTINGS)
        self._start_keys(self._actions.put)
        self._ready_text = _ready_text(model, gpu_failed)
        watch(("display",), values(("display",)), self._session.choose)
        watch(KEY_SETTINGS, keys, self._try_keys)
        watch(MODEL_SETTINGS, loading, self._change_model)
        log.info("dictation ready, Natterpad %s", VERSION)
        self._status.show(Look.READY, self._ready_text, notify=True)
        SuggestionMonitor(self._session.wait_until_idle, self._status.show_suggestions, self._status.tell).start()
        try:
            self._ask_once()
        except Exception:  # dictation works without it
            log.exception("could not look for another microphone")

    def _ask_once(self) -> None:
        """Without a keypad, offer the computer's own microphone, on the thread that records."""
        if keyboard_key() == NO_KEY:
            consent.forget()
        self._microphone.prepare()  # as it may have been plugged in while the speech model was loading
        if self._microphone.has_keypad():
            consent.note_keypad()
        elif (microphone := self._microphone.default()) and consent.offer(microphone):
            self._status.ask()

    def _make_live(self, jobs: queue.Queue, stale_seconds: float) -> Dictation:
        return Dictation(jobs, self._typer, self._focus, self._record, stale_seconds)

    def _make_sessions(self, live: Dictation, _jobs: queue.Queue, _stale_seconds: float) -> Sessions:
        """Adds the pop-up where there is one."""
        return Sessions(live)

    def _try_keys(self) -> bool:
        """False during a phrase, so that it is tried again."""
        if self._session.busy:
            if keyboard_key() == NO_KEY:  # it may have been turned off to stop this very recording
                self._actions.put(Action.KEYBOARD_OFF)
            return False
        if keyboard_key() == NO_KEY:
            consent.forget()
        try:
            self._change_keys()
        except StartError as err:
            self._status.show(Look.PROBLEM, str(err), notify=True)
        return True

    def _change_model(self) -> bool:
        """The old model is used until the new one is ready, and kept if that fails. False during a phrase."""
        if self._session.busy:
            return False
        self._downloading = False
        self._status.show(Look.BUSY, "Loading the new speech model")
        try:
            model, gpu_failed = self._load_model(lambda *news: self._session.busy or self._show_download(*news))
        except Exception:
            log.exception("could not load the new speech model; keeping the old one")
            self._session.wait_until_idle()
            self._status.show(Look.PROBLEM, "The new speech model could not be loaded, so the old one is "
                              "still in use. Correct the model setting before you restart.",
                              notify=True)
            return True
        self._session.wait_until_idle()  # a slow model allows a phrase more time than a fast one
        self._transcriber.use(model)
        self._session.use_stale_seconds(STALE_SECONDS[model.model.device])
        self._ready_text = _ready_text(model, gpu_failed)
        self._status.show(Look.READY, self._ready_text, notify=True)
        return True

    def _phrase_done(self) -> None:
        """Called after each phrase, when the keypad is awake."""

    def _show_room(self, advice: str | None) -> None:
        """Whether the GPU has room for the model. No advice means that it has again."""
        if advice:
            self._status.show(Look.PROBLEM, advice, notify=True)
            return
        self._session.show_again()
        self._show_listening()
        if not self._session.listening:  # looked at last, as the key may be let go meanwhile
            self._status.finish_listening(self._ready_text)

    def _act(self, action: Action) -> None:
        key = TalkKey.KEYBOARD if action in _KEYBOARD else TalkKey.KEYPAD
        if action in _LOGGED:
            log.info(_LOGGED[action])
        match action:
            case Action.PRESS | Action.KEYBOARD_PRESS:
                if not self._session.listening:
                    self._before_press()
                if not self._talk_keys.press(key, self._session):
                    return
                if self._session.listening:  # an earlier phrase may have changed the icon meanwhile
                    self._show_listening()
                self._held_at = time.monotonic()
                self._watch.wake()
            case Action.STILL_HELD | Action.KEYBOARD_STILL_HELD:
                if key is self._talk_keys.used:
                    self._held_at = time.monotonic()
            case Action.RELEASE | Action.KEYBOARD_RELEASE | Action.KEYBOARD_OFF:
                if self._talk_keys.release(key, self._session):
                    self._status.finish_listening(self._ready_text)
            case Action.CANCEL:
                self._session.cancel()
            case Action.CONFIRM:
                window = self._focus.window()
                if not self._session.confirm():  # nothing is on its way to this window
                    self._pass_on_enter(window)
            case Action.LOOK:
                if not self._session.busy:  # and otherwise they were listed just now
                    self._microphone.prepare()
            case Action.OTHER:
                self._disturb()

    def _pass_on_enter(self, window: str | None) -> None:
        """Press it where the user did, once no other key is held that would change what it does."""
        self._disturb()
        deadline = time.monotonic() + _ENTER_WAIT
        while self._focus.window() == window and time.monotonic() < deadline:
            if self._typer.enter():
                return
            time.sleep(0.01)
        log.warning("Enter was not passed on, because the window changed or another key was held")

    def _record(self) -> Recording | None:
        keypad = self._talk_keys.used is TalkKey.KEYPAD
        if not keypad and keyboard_key() == NO_KEY:  # the system may still send it, if the keys couldn't be changed
            log.info("not recording, as keyboard-key is off")
            return None
        try:
            recording = self._microphone.start_recording() if keypad else self._microphone.start_other_recording()
        except consent.NotOpened as why:
            self._status.show(Look.PROBLEM, str(why))
            self._status.tell(str(why))
            return None
        if recording:
            recording.by_keyboard = not keypad
            if keypad:
                consent.note_keypad()
            self._show_listening()
        else:
            name = "AU05 microphone" if keypad else "Microphone"
            self._status.show(Look.PROBLEM, f"{name} not available", notify=True)
        return recording

    def _show_listening(self) -> None:
        """Says which microphone it is, unless it is the keypad's."""
        name = consent.shorten(self._microphone.other_name)
        self._status.show(Look.LISTENING, f"Listening: {name}" if name else "Listening")

    def _release(self) -> None:
        self._session.release()
        self._status.finish_listening(self._ready_text)

    def _clicked(self) -> None:
        self._disturb(add_space=not self._focus.clicks_move_cursor())

    def _disturb(self, add_space: bool = False) -> None:
        self._session.disturb(add_space)
        self._typer.forget()

    def _check_recording(self) -> None:
        """Stop when the dongle is gone, or when the key is no longer held."""
        silent = self._microphone.silent()
        if silent or self._release_missed():
            if self._session.listening:
                log.warning("recording stopped, as %s",
                            "no sound came from the microphone" if silent else "the talk key seems to have been let go")
            self._release()

    def _show_download(self, what: str, done: int, total: int) -> None:
        if not self._downloading:
            self._downloading = True
            self._status.show(Look.BUSY, "Downloading speech recognition. Point at the toad for progress.", notify=True)
        self._status.show_progress(f"Downloading {what}: {100 * done // total}% of {total / 1e9:.1f} GB")
