"""Logs to a small rotating file, because a windowed app has no console."""
import logging
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

log = logging.getLogger("natterpad")


def start_logging(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(path, maxBytes=1_000_000, backupCount=1, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[handler],
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    for noisy in ("faster_whisper", "httpx2", "httpcore2"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    threading.excepthook = _log_thread_error


def _log_thread_error(args: threading.ExceptHookArgs) -> None:
    log.error("thread failed", exc_info=(args.exc_type, args.exc_value, args.exc_traceback))
