"""Linux daemon: grabs the keypad and runs dictation until systemd stops it."""
import logging
import os
import queue
import resource
import threading
import time
from functools import partial

from evdev import UInput

from ..battery_monitor import BatteryMonitor
from ..config import RESCAN_SECONDS, STALE_SECONDS
from ..dictation import Dictation
from ..popup_session import PopupDictation
from ..settings import get
from ..transcriber import Transcriber
from ..worker import dictation_worker
from .battery import ask
from .focus import DesktopFocus
from .instance import claim_instance
from .keypad import Keypad, find_keyboard
from .model import load_model
from .old_name import claim_old_instance
from .popup import HelperPopup
from .recorder import start_recording
from .typer import Typer

log = logging.getLogger("natterpad")


def wait_for_keyboard():
    while not (dev := find_keyboard()):
        time.sleep(RESCAN_SECONDS)
    return dev


def make_session(jobs: queue.Queue, popup: HelperPopup, stale_seconds: float) -> Dictation:
    typer, focus = Typer(), DesktopFocus()
    if get("display") == "popup" and popup.start():
        return PopupDictation(jobs, typer, focus, start_recording, stale_seconds, popup)
    return Dictation(jobs, typer, focus, start_recording, stale_seconds)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))  # a crash dump could hold dictated words
    _locks = claim_instance(), claim_old_instance()  # held until the process ends
    jobs: queue.Queue = queue.Queue()
    model = load_model()
    popup = HelperPopup()
    session = make_session(jobs, popup, STALE_SECONDS[model.model.device])
    battery = BatteryMonitor(ask, lambda: session.busy, popup)
    battery.start()
    worker = threading.Thread(target=dictation_worker, daemon=True,
                              args=(jobs, Transcriber(model), session, partial(os._exit, 1), battery.phrase_done))
    worker.start()
    dev = wait_for_keyboard()
    passthrough = UInput.from_device(dev, name="natterpad-passthrough")
    log.info("dictation ready")
    while True:
        dev = dev or wait_for_keyboard()
        keypad = None
        try:
            keypad = Keypad(dev, passthrough, session.press, session.release, session.cancel,
                            session.disturb)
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
