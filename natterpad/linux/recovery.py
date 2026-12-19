"""Puts the version before an update back. It needs only Python's own library, as anything else may be broken.

After an update that was cut short, run.sh runs the previous version's copy of this: recovery FOLDER
"""
import sys
from collections.abc import Callable
from pathlib import Path

from ..updates.errors import UpdateError
from ..version import VERSION
from . import service
from .checkout import Checkout, Progress
from .instance import claim_instance
from .quiet import quiet
from .signals import Interrupts, ignored
from .steps import find_uv, forget_compiled, run, say

UPDATING = "natterpad-update", "Another update is running."
_LONGEST_START = 300.0  # its speech model is already here


def go_back(checkout: Checkout) -> None:
    """Does every step that it can. If one fails, the next `natterpad update` tries them all again."""
    with ignored():
        # This is the previous version's code, so VERSION is the one to go back to.
        before = checkout.progress() or Progress(VERSION, service.is_installed(checkout.folder), install=True)
        say(f"Going back to Natterpad {before.version}. This can't be stopped with Ctrl+C.")
        checkout.restore()
        forget_compiled(checkout.folder)
        # An interrupted uv can leave packages that look complete but aren't.
        problems = _failure(lambda: run(checkout.folder, find_uv(), "sync", "--locked", "--reinstall",
                                        own_session=True))
        if before.install:
            problems += _failure(lambda: run(checkout.folder, "./install.sh", "--no-start"))
        stopped = _failure(lambda: _restart(before.version)) if before.running else []
        if not problems:
            checkout.finish()
    if problems:
        raise UpdateError(f"Going back to {before.version} isn't finished: {'; '.join(problems + stopped)}. "
                          "Run natterpad update to try again.")
    if stopped:
        raise UpdateError(f"Natterpad {before.version} was put back, but {stopped[0]}. "
                          "See: journalctl --user -u natterpad")


def _restart(version: str) -> None:
    service.restart()
    if not service.starts(version, _LONGEST_START):
        raise UpdateError("it doesn't start")


def _failure(step: Callable[[], None]) -> list[str]:
    try:
        step()
        return []
    except (OSError, UpdateError) as err:
        return [str(err)]


def main() -> None:
    interrupts = Interrupts()
    checkout = Checkout(Path(sys.argv[1]))
    with claim_instance(*UPDATING):
        if not checkout.unfinished():  # another update was at work a moment ago
            return
        say("The last update was cut short.")
        try:
            with quiet():
                interrupts.hold()
                go_back(checkout)
        except (OSError, ValueError, UpdateError) as err:
            sys.exit(f"natterpad: {err}")
        except KeyboardInterrupt:
            sys.exit("natterpad: Stopped before anything was put back. Run natterpad update to try again.")


if __name__ == "__main__":
    main()
