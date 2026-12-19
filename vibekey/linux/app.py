"""Linux daemon: grabs the keypad and runs dictation until systemd stops it."""
import logging
import os
import queue
import threading
import time
from functools import partial

from evdev import UInput

from ..config import RESCAN_SECONDS, STALE_SECONDS
from ..dictation import Dictation
from ..transcriber import Transcriber
from ..worker import dictation_worker
from .focus import focused_window
from .keypad import Keypad, find_keyboard
from .model import load_model
from .recorder import start_recording
from .typer import Typer

log = logging.getLogger("vibekey")


def wait_for_keyboard():
    while not (dev := find_keyboard()):
        time.sleep(RESCAN_SECONDS)
    return dev


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    jobs: queue.Queue = queue.Queue()
    model = load_model()
    session = Dictation(jobs, Typer(), start_recording, focused_window,
                        STALE_SECONDS[model.model.device])
    worker = threading.Thread(target=dictation_worker, daemon=True,
                              args=(jobs, Transcriber(model), session, partial(os._exit, 1)))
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
