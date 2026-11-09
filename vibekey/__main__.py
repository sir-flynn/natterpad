"""VibeKey daemon: hold the mic key to dictate into the focused window."""
import logging
import os
import queue
import threading
import time

from evdev import UInput

from .config import MAX_FAILURES, RESCAN_SECONDS, STALE_SECONDS
from .keypad import Keypad, find_keyboard
from .recorder import Recording, secure_runtime_dir, start_recording
from .transcriber import Transcriber
from .typer import Typer

log = logging.getLogger("vibekey")


def dictation_worker(jobs: queue.Queue, transcriber: Transcriber, typer: Typer) -> None:
    failures = 0
    while True:
        rec: Recording = jobs.get()
        try:
            wav = rec.finish()
            if not wav:
                continue
            text = transcriber.transcribe(wav)
            age = time.monotonic() - rec.released_at
            if age > STALE_SECONDS:
                log.warning("dropping transcript finished %.1fs after release (focus may have moved)", age)
            elif text:
                typer.type(text + " ")
            log.info("transcribed %d chars, %.2fs after release", len(text), age)
            failures = 0
        except Exception:
            failures += 1
            log.exception("dictation failed (%d in a row)", failures)
            if failures >= MAX_FAILURES:
                os._exit(1)  # let systemd restart with a fresh CUDA context
        finally:
            rec.discard()


class PushToTalk:
    def __init__(self, jobs: queue.Queue) -> None:
        self._jobs = jobs
        self._rec: Recording | None = None

    def press(self) -> None:
        if not self._rec:
            self._rec = start_recording()

    def release(self) -> None:
        if self._rec:
            self._rec.release()
            self._jobs.put(self._rec)
            self._rec = None


def wait_for_keyboard():
    while not (dev := find_keyboard()):
        time.sleep(RESCAN_SECONDS)
    return dev


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    secure_runtime_dir()
    jobs: queue.Queue = queue.Queue()
    worker = threading.Thread(target=dictation_worker, daemon=True,
                              args=(jobs, Transcriber(), Typer()))
    worker.start()
    ptt = PushToTalk(jobs)
    dev = wait_for_keyboard()
    passthrough = UInput.from_device(dev, name="vibekey-passthrough")
    log.info("dictation ready")
    while True:
        dev = dev or wait_for_keyboard()
        keypad = None
        try:
            keypad = Keypad(dev, passthrough, ptt.press, ptt.release)
            log.info("attached to %s", dev.path)
            keypad.run()
        except OSError as err:
            log.warning("keypad lost: %s", err)
        finally:
            if keypad:
                keypad.close()
            else:
                dev.close()
            ptt.release()
        dev = None
        time.sleep(RESCAN_SECONDS)


if __name__ == "__main__":
    main()
