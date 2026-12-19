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
from ..popup import notice
from ..popup_session import PopupDictation
from ..sessions import Sessions
from ..settings_watch import watch
from ..transcriber import Transcriber
from ..worker import dictation_worker
from .battery import ask
from .focus import DesktopFocus
from .keypad import Keypad, find_keyboard
from .model import load_model
from .popup import HelperPopup
from .recorder import start_recording
from .typer import Typer

log = logging.getLogger("vibekey")


def wait_for_keyboard():
    while not (dev := find_keyboard()):
        time.sleep(RESCAN_SECONDS)
    return dev


def claim_instance() -> TextIO:
    """Exit if VibeKey is already running. The lock lasts as long as the returned file is open."""
    folder = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    lock = Path(folder, "vibekey.lock").open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lock.close()
        sys.exit("VibeKey is already running. Stop it first with: systemctl --user stop vibekey")
    return lock


def make_sessions(jobs: queue.Queue, popup: HelperPopup, stale_seconds: float) -> Sessions:
    parts = jobs, Typer(), DesktopFocus(), start_recording, stale_seconds
    return Sessions(Dictation(*parts), PopupDictation(*parts, popup), popup.start)


def change_model(transcriber: Transcriber, sessions: Sessions, popup: HelperPopup) -> bool:
    """The old model is used until the new one is ready, and kept if that fails."""
    try:
        model = load_model()
    except Exception:
        log.exception("could not load the new speech model; keeping the old one")
        popup.show(notice("The new speech model could not be loaded, so the old one is still in use."))
        return True
    transcriber.use(model)
    sessions.use_stale_seconds(STALE_SECONDS[model.model.device])
    log.info("using the new speech model")
    return True


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))  # a crash dump could hold dictated words
    _lock = claim_instance()  # held until the process ends
    jobs: queue.Queue = queue.Queue()
    model = load_model()
    popup = HelperPopup()
    transcriber = Transcriber(model)
    session = make_sessions(jobs, popup, STALE_SECONDS[model.model.device])
    battery = BatteryMonitor(ask, lambda: session.busy, popup)
    battery.start()
    watch(("display",), session.choose)
    watch(("model", "device", "compute"), lambda: change_model(transcriber, session, popup))
    worker = threading.Thread(target=dictation_worker, daemon=True,
                              args=(jobs, transcriber, session, partial(os._exit, 1), battery.phrase_done))
    worker.start()
    dev = wait_for_keyboard()
    passthrough = UInput.from_device(dev, name="vibekey-passthrough")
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
