"""Linux daemon: runs dictation, with the keypad whenever it is connected, until systemd stops it."""
import logging
import os
import queue
import resource
import threading
import time
from collections.abc import Callable
from functools import partial

from evdev import UInput
from faster_whisper import WhisperModel

from .. import consent
from ..battery import ask
from ..battery_monitor import BatteryMonitor
from ..config import RESCAN_SECONDS, STALE_SECONDS
from ..dictation import Dictation
from ..lights import LightSetter
from ..milestones import Milestones
from ..popup import notice
from ..popup_session import PopupDictation
from ..recording import Recording
from ..sessions import Sessions
from ..settings import KEY_SETTINGS, NO_KEY, keyboard_key
from ..settings_watch import MODEL_SETTINGS, values, watch
from ..suggestion_monitor import SuggestionMonitor
from ..talk_keys import TalkKey, TalkKeys
from ..talk_light import TalkLight
from ..tone import Voice
from ..transcriber import Transcriber
from ..updates.monitor import UpdateMonitor
from ..usual_voice import OTHER_VOICE_FILE, VOICE_FILE
from ..version import VERSION, Version
from ..worker import dictation_worker
from . import service
from .desktop_entry import add_entry
from .focus import DesktopFocus
from .instance import claim_instance
from .keyboard_key import KeyboardKey
from .keypad import Keypad, find_keyboard
from .keypad_link import exchange
from .model import load_model
from .old_name import claim_old_instance
from .other_input import HelperOtherInput
from .popup import HelperPopup
from .question import ask_once
from .quiet_server import serve
from .recorder import start_other_recording, start_recording
from .tray import HelperTray
from .tray_state import State
from .typer import Typer
from .update_notice import say, tell

log = logging.getLogger("natterpad")


def wait_for_keyboard():
    while not (dev := find_keyboard()):
        time.sleep(RESCAN_SECONDS)
    return dev


def record(tray: HelperTray, talk_keys: TalkKeys, tell: Callable[[str], None]) -> Recording | None:
    """tell shows the user something."""
    keypad = talk_keys.used is TalkKey.KEYPAD
    if not keypad and keyboard_key() == NO_KEY:  # it may just have been turned off
        log.info("not recording, as keyboard-key is off")
        return None
    try:
        recording = start_recording() if keypad else start_other_recording()
    except consent.NotOpened as why:
        tray.change(problem=str(why))
        tell(str(why))
        return None
    if recording:
        recording.by_keyboard = not keypad
        tray.change(listening=True, microphone=consent.shorten(recording.other_microphone), problem="")
    else:
        tray.change(problem=f"{'AU05 microphone' if keypad else 'Microphone'} not available")
    return recording


def make_sessions(jobs: queue.Queue, popup: HelperPopup, tray: HelperTray, talk_keys: TalkKeys,
                  stale_seconds: float, other_input: HelperOtherInput) -> Sessions:
    focus = DesktopFocus()
    focus.window()  # the first answer is slow
    parts = jobs, Typer(), focus, partial(record, tray, talk_keys, partial(say, popup)), stale_seconds
    return Sessions(Dictation(*parts), PopupDictation(*parts, popup, other_input), popup.start)


def ready_text(model: WhisperModel) -> str:
    return f"Ready on the {'GPU' if model.model.device == 'cuda' else 'CPU'}"


def change_model(transcriber: Transcriber, sessions: Sessions, popup: HelperPopup, tray: HelperTray) -> bool:
    """The old model is used until the new one is ready, and kept if that fails."""
    tray.change(loading="Loading the new speech model")
    try:
        model = load_model()
    except Exception:
        log.exception("could not load the new speech model; keeping the old one")
        text = ("The new speech model could not be loaded, so the old one is still in use. "
                "Correct the model setting before you restart.")
        popup.show(notice(text))
        tray.change(loading="", problem=text)
        return True
    sessions.wait_until_idle()  # a slow model allows a phrase more time than a fast one
    transcriber.use(model)
    sessions.use_stale_seconds(STALE_SECONDS[model.model.device])
    tray.change(loading="", ready=ready_text(model), problem="")
    log.info("using the new speech model")
    return True


def show_room(sessions: Sessions, popup: HelperPopup, tray: HelperTray, advice: str | None) -> None:
    """Whether the GPU has room for the model. No advice means that it has again."""
    tray.change(problem=advice or "")
    if advice:
        popup.show(notice(advice))
    elif not sessions.show_again():
        popup.hide()


def release(key: TalkKey, talk_keys: TalkKeys, sessions: Sessions, tray: HelperTray) -> None:
    if talk_keys.release(key, sessions):
        tray.change(listening=False)


def follow_keypad(on_press: Callable[[], None], on_release: Callable[[], None], session: Sessions,
                  tray: HelperTray) -> None:
    """Use the keypad whenever it is connected. Never returns."""
    passthrough = None
    while True:
        dev = wait_for_keyboard()
        keypad = None
        try:
            passthrough = passthrough or UInput.from_device(dev, name="natterpad-passthrough")
            keypad = Keypad(dev, passthrough, on_press, on_release, session.cancel,
                            session.disturb, session.confirm)
            log.info("attached to %s", dev.path)
            tray.change(keypad=True)
            consent.note_keypad()
            keypad.run()
        except OSError as err:
            log.warning("keypad lost: %s", err)
        finally:
            if keypad:
                keypad.close()
            else:
                dev.close()
            on_release()
            tray.change(keypad=False)
        time.sleep(RESCAN_SECONDS)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))  # a crash dump could hold dictated words
    _locks = claim_instance(), claim_old_instance()  # held until the process ends
    jobs: queue.Queue = queue.Queue()
    loading = values(MODEL_SETTINGS)
    popup = HelperPopup()
    tray = HelperTray(State(is_service=service.is_this_process()), partial(say, popup))
    add_entry()
    watch(("tray",), values(("tray",)), tray.follow_setting)
    model = load_model()
    tray.change(loading="", ready=ready_text(model))
    transcriber = Transcriber(model, Voice(VOICE_FILE), Voice(OTHER_VOICE_FILE))
    talk_keys, other_input = TalkKeys(), HelperOtherInput()
    session = make_sessions(jobs, popup, tray, talk_keys, STALE_SECONDS[model.model.device], other_input)
    tray.speak_after(session.wait_until_idle)
    battery = BatteryMonitor(partial(ask, exchange), lambda: session.busy, popup,
                             lambda level: tray.change(battery=level))
    battery.start()
    milestones = Milestones(lambda: session.busy or battery.warning, popup)
    milestones.start()
    LightSetter(exchange, lambda: session.busy).start()
    talk_light = TalkLight(exchange, lambda: session.listening)
    talk_light.start()
    watch(("display",), values(("display",)), session.choose)
    watch(MODEL_SETTINGS, loading, lambda: change_model(transcriber, session, popup, tray))
    worker = threading.Thread(target=dictation_worker, daemon=True,
                              args=(jobs, transcriber, session, partial(os._exit, 1),
                                    lambda: (battery.phrase_done(), milestones.phrase_done()),
                                    partial(show_room, session, popup, tray)))
    worker.start()
    serve(session)

    def found(version: Version, news: bool) -> None:
        tray.change(update=version)
        if news:
            tell(popup, version)

    UpdateMonitor(session.wait_until_idle, found).start()
    SuggestionMonitor(session.wait_until_idle, lambda count: tray.change(suggestions=count),
                      partial(say, popup)).start()

    def press() -> None:
        if talk_keys.press(TalkKey.KEYPAD, session):
            talk_light.pressed()

    keyboard = KeyboardKey(lambda: talk_keys.press(TalkKey.KEYBOARD, session),
                           partial(release, TalkKey.KEYBOARD, talk_keys, session, tray), tray, partial(say, popup),
                           other_input)
    keyboard.start()
    watch(KEY_SETTINGS, values(KEY_SETTINGS), keyboard.follow_setting)
    log.info("dictation ready, Natterpad %s", VERSION)
    threading.Thread(target=ask_once, args=(partial(say, popup),), name="question", daemon=True).start()
    follow_keypad(press, partial(release, TalkKey.KEYPAD, talk_keys, session, tray), session, tray)
