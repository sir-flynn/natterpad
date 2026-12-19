"""Mac app: a menu bar icon with dictation behind it."""
import argparse
import logging
import os
import resource
import sys
from functools import partial

from AppKit import NSAlert, NSApplication
from Foundation import NSActivityUserInitiatedAllowingIdleSystemSleep, NSProcessInfo

from ..desktop.logs import start_logging
from ..desktop.updates import Updates
from ..version import VERSION
from .control import start
from .engine import MacEngine
from .instance import Instance
from .menu import MenuBar
from .paths import LOG_FILE, app_bundle
from .python_helper import run_python_helper
from .self_test import run_self_test
from .update import clean_up, prepare


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="Natterpad")
    parser.add_argument("--version", action="version", version=VERSION)
    parser.add_argument("--restarted", action="store_true", help="wait for the previous Natterpad to finish")
    parser.add_argument("--self-test", nargs=2, metavar=("WAV", "WORDS"),
                        help="check that this WAV file (16 kHz mono) is transcribed as these words")
    return parser.parse_args()


class App:
    def __init__(self) -> None:
        self._menu = MenuBar(on_restart=self.restart, on_quit=self.quit, on_update=lambda: self._updates.install())
        self._updates = Updates(self._menu, partial(prepare, self.quit), clean_up)
        # Without this, macOS slows down an app that has no window.
        self._activity = NSProcessInfo.processInfo().beginActivityWithOptions_reason_(
            NSActivityUserInitiatedAllowingIdleSystemSleep, "Waiting for the talk key")

    def run(self) -> None:
        engine = MacEngine(self._menu, on_fatal=self.restart, on_sessions=self._updates.use)

        def begin() -> None:
            self._updates.start()
            engine.run()

        self._menu.run(on_ready=begin)

    def restart(self) -> None:
        start("--restarted")
        self.quit()

    def quit(self) -> None:
        """End at once. Waiting for the transcription threads could take seconds."""
        logging.shutdown()
        os._exit(0)


def _tell(text: str) -> None:
    NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
    alert = NSAlert.alloc().init()
    alert.setMessageText_(text)
    alert.runModal()


def _not_installed() -> bool:
    """Opened from the disk image or a download. Permissions and Start at Login need a fixed place."""
    bundle = app_bundle()
    return bundle is not None and bool(os.statvfs(bundle).f_flag & os.ST_RDONLY)  # as macOS mounts both


def main() -> None:
    if run_python_helper(sys.argv[1:]):
        return
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))  # a memory dump could hold dictated words
    arguments = _arguments()
    start_logging(LOG_FILE)
    if arguments.self_test:
        sys.exit(run_self_test(*arguments.self_test))
    if _not_installed():
        _tell("Drag Natterpad to your Applications folder, then open it from there.")
        return
    instance = Instance()
    if not instance.claim(wait=arguments.restarted):
        _tell("Natterpad is already running. Look for its icon in the menu bar.")
        return
    App().run()
