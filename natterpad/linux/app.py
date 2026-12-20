"""Linux daemon: grabs the keypad and runs dictation until systemd stops it."""
import logging
import os
import queue
import resource
import threading
import time
from functools import partial

from evdev import UInput

from ..battery import ask
from ..battery_monitor import BatteryMonitor
from ..config import RESCAN_SECONDS, STALE_SECONDS
from ..dictation import Dictation
from ..lights import LightSetter
from ..milestones import Milestones
from ..popup import notice
from ..popup_session import PopupDictation
from ..sessions import Sessions
from ..settings_watch import MODEL_SETTINGS, values, watch
from ..talk_light import TalkLight
from ..tone import Voice
from ..transcriber import Transcriber
from ..updates.monitor import UpdateMonitor
from ..usual_voice import VOICE_FILE
from ..worker import dictation_worker
from .focus import DesktopFocus
from .instance import claim_instance
from .keypad import Keypad, find_keyboard
from .keypad_link import exchange
from .model import load_model
from .old_name import claim_old_instance
from .popup import HelperPopup
from .quiet_server import serve
from .recorder import start_recording
from .typer import Typer
from .update_notice import tell

log = logging.getLogger("natterpad")


def wait_for_keyboard():
    while not (dev := find_keyboard()):
        time.sleep(RESCAN_SECONDS)
    return dev


def make_sessions(jobs: queue.Queue, popup: HelperPopup, stale_seconds: float) -> Sessions:
    focus = DesktopFocus()
    focus.window()  # the first answer is slow
    parts = jobs, Typer(), focus, start_recording, stale_seconds
    return Sessions(Dictation(*parts), PopupDictation(*parts, popup), popup.start)


def change_model(transcriber: Transcriber, sessions: Sessions, popup: HelperPopup) -> bool:
    """The old model is used until the new one is ready, and kept if that fails."""
    try:
        model = load_model()
    except Exception:
        log.exception("could not load the new speech model; keeping the old one")
        popup.show(notice("The new speech model could not be loaded, so the old one is still in use. "
                          "Correct the model setting before you restart."))
        return True
    sessions.wait_until_idle()  # a slow model allows a phrase more time than a fast one
    transcriber.use(model)
    sessions.use_stale_seconds(STALE_SECONDS[model.model.device])
    log.info("using the new speech model")
    return True


def show_room(sessions: Sessions, popup: HelperPopup, advice: str | None) -> None:
    """Whether the GPU has room for the model. No advice means that it has again."""
    if advice:
        popup.show(notice(advice))
    elif not sessions.show_again():
        popup.hide()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))  # a crash dump could hold dictated words
    _locks = claim_instance(), claim_old_instance()  # held until the process ends
    jobs: queue.Queue = queue.Queue()
    loading = values(MODEL_SETTINGS)
    model = load_model()
    popup = HelperPopup()
    transcriber = Transcriber(model, Voice(VOICE_FILE))
    session = make_sessions(jobs, popup, STALE_SECONDS[model.model.device])
    battery = BatteryMonitor(partial(ask, exchange), lambda: session.busy, popup)
    battery.start()
    milestones = Milestones(lambda: session.busy or battery.warning, popup)
    milestones.start()
    LightSetter(exchange, lambda: session.busy).start()
    talk_light = TalkLight(exchange, lambda: session.listening)
    talk_light.start()
    watch(("display",), values(("display",)), session.choose)
    watch(MODEL_SETTINGS, loading, lambda: change_model(transcriber, session, popup))
    worker = threading.Thread(target=dictation_worker, daemon=True,
                              args=(jobs, transcriber, session, partial(os._exit, 1),
                                    lambda: (battery.phrase_done(), milestones.phrase_done()),
                                    partial(show_room, session, popup)))
    worker.start()
    serve(session)
    UpdateMonitor(session.wait_until_idle, lambda version, news: news and tell(popup, version)).start()

    def press() -> None:
        session.press()
        talk_light.pressed()

    dev = wait_for_keyboard()
    passthrough = UInput.from_device(dev, name="natterpad-passthrough")
    log.info("dictation ready")
    while True:
        dev = dev or wait_for_keyboard()
        keypad = None
        try:
            keypad = Keypad(dev, passthrough, press, session.release, session.cancel,
                            session.disturb, session.confirm)
            log.info("attached to %s", dev.path)
            keypad.run()
        except OSError as err:
            log.warning("keypad lost: %s", err)
        finally:
            if keypad:
                keypad.close()
            else:
                dev.close()
            session.release()
        dev = None
        time.sleep(RESCAN_SECONDS)
