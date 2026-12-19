"""Windows app: a tray icon with dictation behind it."""
import argparse
import logging
import os
import sys

from ..desktop.logs import start_logging
from ..desktop.updates import Updates
from .control import start
from .engine import WindowsEngine
from .instance import Instance, stop_running
from .paths import LOG_FILE
from .self_test import run_self_test
from .tray import Tray
from .update import clean_up, prepare
from .winapi import MB_ICONINFORMATION, MB_SETFOREGROUND, SEM_NOGPFAULTERRORBOX, kernel32, user32


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="Natterpad")
    parser.add_argument("--restarted", action="store_true", help="wait for the previous Natterpad to finish")
    parser.add_argument("--stop", action="store_true", help="quit a running Natterpad")
    parser.add_argument("--self-test", nargs=2, metavar=("WAV", "WORDS"),
                        help="check that this WAV file (16 kHz mono) is transcribed as these words")
    return parser.parse_args()


class App:
    def __init__(self) -> None:
        self._tray = Tray(on_restart=self.restart, on_quit=self.quit, on_update=lambda: self._updates.install())
        self._updates = Updates(self._tray, prepare, clean_up)

    def run(self) -> None:
        engine = WindowsEngine(self._tray, on_fatal=self.restart, on_sessions=self._updates.use)

        def begin() -> None:
            self._updates.start()
            engine.run()

        self._tray.run(on_ready=begin)

    def restart(self) -> None:
        start("--restarted")
        self.quit()

    def quit(self) -> None:
        """End at once. Waiting for the transcription threads could take seconds."""
        self._tray.hide()
        logging.shutdown()
        os._exit(0)


def main() -> None:
    kernel32.SetErrorMode(SEM_NOGPFAULTERRORBOX)  # a crash report could hold dictated words
    arguments = _arguments()
    if arguments.stop:
        sys.exit(0 if stop_running() else 1)
    start_logging(LOG_FILE)
    if arguments.self_test:
        sys.exit(run_self_test(*arguments.self_test))
    instance = Instance()
    if not instance.claim(wait=arguments.restarted):
        user32.MessageBoxW(None, "Natterpad is already running. Look for its icon near the clock.", "Natterpad",
                           MB_ICONINFORMATION | MB_SETFOREGROUND)
        return
    app = App()
    instance.on_stop(app.quit)
    app.run()
