"""Linux daemon: grabs the keypad and runs dictation until systemd stops it."""
import fcntl
import logging
import os
import queue
import resource
import sys
import threading
import time
from functools import partial
from pathlib import Path
from typing import TextIO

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
from .keypad import Keypad, find_keyboard
from .model import load_model
from .popup import HelperPopup
from .recorder import start_recording
from .typer import Typer

log = logging.getLogger("natterpad")


def wait_for_keyboard():
    while not (dev := find_keyboard()):
        time.sleep(RESCAN_SECONDS)
    return dev


def claim_instance() -> TextIO:
    """Exit if Natterpad is already running. The lock lasts as long as the returned file is open."""
    folder = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    lock = Path(folder, "natterpad.lock").open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lock.close()
        sys.exit("Natterpad is already running. Stop it first with: systemctl --user stop natterpad")
    return lock


def make_session(jobs: queue.Queue, popup: HelperPopup, stale_seconds: float) -> Dictation:
    typer, focus = Typer(), DesktopFocus()
    if get("display") == "popup" and popup.start():
        return PopupDictation(jobs, typer, focus, start_recording, stale_seconds, popup)
    return Dictation(jobs, typer, focus, start_recording, stale_seconds)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))  # a crash dump could hold dictated words
    _lock = claim_instance()  # held until the process ends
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
