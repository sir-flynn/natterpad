"""The Mac app's keys, microphone, speech model and typing."""
import logging
import queue
import time
from collections.abc import Callable

import Quartz

from ..desktop.actions import Action
from ..desktop.engine import Engine, StartError
from ..desktop.look import Look, Status
from ..desktop.microphone import Microphone
from ..desktop.model import Loaded, Report
from ..dictation import Dictation
from ..recording import Recording
from ..sessions import Sessions
from ..settings import keys
from .carbon import is_secure_event_input_enabled
from .focus import MacFocus, MousePointer
from .hotkeys import HotKeys
from .key_codes import CODES
from .main_thread import on_main_thread
from .microphone import CORE_AUDIO
from .model import load_model
from .other_keys import OtherKeys
from .permissions import PERMISSIONS, Permission, missing
from .session import MacDictation
from .typer import Typer

log = logging.getLogger(__name__)

_PERMISSION_POLL = 1.0


class MacEngine(Engine):
    _WATCH_SECONDS = 0.05  # asking another app about its windows is slower than on Windows

    def __init__(self, status: Status, on_fatal: Callable[[], None], on_sessions: Callable[[Sessions], None]) -> None:
        focus = MacFocus()
        super().__init__(status, Microphone(CORE_AUDIO), Typer(focus), focus, MousePointer(focus), on_fatal,
                         on_sessions)
        self._keys_were_hidden = False
        self._seen_held = False

    def _start(self) -> None:
        for permission in PERMISSIONS:
            self._wait_for(permission)
        super()._start()

    def _wait_for(self, permission: Permission) -> None:
        if permission.granted():
            return
        log.info("waiting for the %s permission", permission.page)
        self._status.show(Look.PROBLEM, _needs(permission))
        permission.request()
        while not permission.granted():
            time.sleep(_PERMISSION_POLL)
        if permission.needs_restart:
            log.info("restarting to use the %s permission", permission.page)
            self._on_fatal()

    def _load_model(self, report: Report) -> Loaded:
        return load_model(report)

    def _make_live(self, jobs: queue.Queue, stale_seconds: float) -> Dictation:
        return MacDictation(jobs, self._typer, self._focus, self._record, stale_seconds)

    def _start_keys(self, emit: Callable[[Action], None]) -> None:
        talk, cancel = keys()
        self._other_keys = OtherKeys(lambda: emit(Action.OTHER))
        self._note_codes(talk, cancel)
        if not self._other_keys.ensure_running():
            raise StartError("macOS is not letting Natterpad use its permissions yet. Choose Restart.")
        self._emit = emit
        self._hot_keys = HotKeys(emit, talk, cancel)
        on_main_thread(self._hot_keys.register)

    def _change_keys(self) -> None:
        talk, cancel = keys()
        new = HotKeys(self._emit, talk, cancel)
        on_main_thread(lambda: new.replace(self._hot_keys))
        self._hot_keys = new
        self._note_codes(talk, cancel)

    def _note_codes(self, talk: str, cancel: str) -> None:
        self._talk_code = CODES[talk]
        self._other_keys.own_codes = {CODES[talk], CODES[cancel]}

    def _record(self) -> Recording | None:
        if wanted := missing():  # turned off while Natterpad was running
            for permission in wanted:
                self._wait_for(permission)
            self._forget_keys()
            self._status.show(Look.READY, self._ready_text)
            return None  # the key was pressed long ago
        if self._focus.in_password_field():
            log.info("not recording in a password field")
            self._status.show(Look.PROBLEM, "The keyboard is protected, as in a password field")
            return None
        if not self._other_keys.ensure_running():
            self._on_fatal()
        self._seen_held = False
        return super()._record()

    def _forget_keys(self) -> None:
        """Drop the keys pressed during a wait, as an old Cancel would delete a word now."""
        while not self._actions.empty():
            self._actions.get_nowait()

    def _check_recording(self) -> None:
        hidden = is_secure_event_input_enabled()
        if hidden or self._keys_were_hidden:
            # Other keys can't be noticed, so one may have been pressed. In a terminal, the space still belongs.
            self._disturb(add_space=not self._focus.clicks_move_cursor())
        self._keys_were_hidden = hidden
        if hidden and self._focus.in_password_field():
            self._release()
        super()._check_recording()

    def _release_missed(self) -> bool:
        """Believes that the key is up only after having seen it down."""
        held = Quartz.CGEventSourceKeyState(Quartz.kCGEventSourceStateHIDSystemState, self._talk_code)
        missed = self._seen_held and not held
        self._seen_held = held
        return missed


def _needs(permission: Permission) -> str:
    return f"Needs the {permission.page} permission {permission.reason}"
