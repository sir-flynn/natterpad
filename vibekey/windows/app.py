"""Windows app: a tray icon with dictation behind it."""
import argparse
import logging
import os
import subprocess
import sys

from .engine import Engine
from .instance import Instance, stop_running
from .logs import start_logging
from .self_test import run_self_test
from .tray import Tray
from .winapi import MB_ICONINFORMATION, MB_SETFOREGROUND, user32

log = logging.getLogger("vibekey")


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="VibeKey")
    parser.add_argument("--restarted", action="store_true", help="wait for the previous VibeKey to finish")
    parser.add_argument("--stop", action="store_true", help="quit a running VibeKey")
    parser.add_argument("--self-test", nargs=2, metavar=("WAV", "WORDS"),
                        help="check that this WAV file (16 kHz mono) is transcribed as these words")
    return parser.parse_args()


def _restart() -> None:
    command = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, "-m", "vibekey"]
    subprocess.Popen([*command, "--restarted"])
    _exit()


def _exit() -> None:
    """End at once. Waiting for the transcription threads could take seconds."""
    logging.shutdown()
    os._exit(0)


def main() -> None:
    arguments = _arguments()
    if arguments.stop:
        sys.exit(0 if stop_running() else 1)
    start_logging()
    if arguments.self_test:
        sys.exit(run_self_test(*arguments.self_test))
    instance = Instance()
    if not instance.claim(wait=arguments.restarted):
        user32.MessageBoxW(None, "VibeKey is already running. Look for its icon near the clock.", "VibeKey",
                           MB_ICONINFORMATION | MB_SETFOREGROUND)
        return
    tray = Tray(on_restart=_restart)
    instance.on_stop(tray.stop)
    tray.run(on_ready=Engine(tray, on_fatal=_restart).run)
    _exit()
