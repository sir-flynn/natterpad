"""VibeKey daemon: hold the mic key to dictate into the focused window."""
import logging
import queue
import threading
import time

from .config import RESCAN_SECONDS
from .keypad import Keypad, find_keyboard
from .recorder import Recorder
from .transcriber import Transcriber
from .typer import Typer

log = logging.getLogger("vibekey")


def dictation_worker(jobs: queue.Queue, recorder: Recorder) -> None:
    transcriber = Transcriber()
    typer = Typer()
    log.info("dictation ready")
    while True:
        wav = jobs.get()
        try:
            started = time.monotonic()
            text = transcriber.transcribe(wav)
            log.info("transcribed %d chars in %.2fs", len(text), time.monotonic() - started)
            if text:
                typer.type(text + " ")
        except Exception:
            log.exception("transcription failed")
        finally:
            recorder.discard()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    recorder = Recorder()
    jobs: queue.Queue = queue.Queue()
    threading.Thread(target=dictation_worker, args=(jobs, recorder), daemon=True).start()

    def on_release() -> None:
        wav = recorder.stop()
        if wav:
            jobs.put(wav)

    while True:
        dev = find_keyboard()
        if not dev:
            time.sleep(RESCAN_SECONDS)
            continue
        log.info("attached to %s", dev.path)
        keypad = Keypad(dev, recorder.start, on_release)
        try:
            keypad.run()
        except OSError:
            log.warning("keypad disconnected")
        finally:
            recorder.stop()
            keypad.close()


if __name__ == "__main__":
    main()
