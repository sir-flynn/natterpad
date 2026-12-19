"""`natterpad update` on Linux: moves the git folder to the newest release, and back again if that fails."""
import subprocess
from pathlib import Path

from ..updates.errors import UpdateError
from ..updates.manifest import notes_url
from ..updates.releases import find_newer
from ..version import CURRENT, VERSION
from . import service
from .approval import Approval
from .checkout import Checkout, Progress
from .instance import claim_instance
from .quiet import quiet
from .recovery import UPDATING, go_back
from .signals import Interrupts
from .steps import find_uv, forget_compiled, run, say

_FOLDER = Path(__file__).resolve().parents[2]
_INSTALLED = ("install.sh", "deploy", "gnome")  # what install.sh copies out of this folder
_LONGEST_START = 6 * 3600.0  # a release may need a new speech model, which is a large download


def update() -> None:
    interrupts = Interrupts()
    approval = Approval()
    with claim_instance(*UPDATING):
        try:
            _update(Checkout(_FOLDER), interrupts, approval)
        except KeyboardInterrupt:
            raise UpdateError("Stopped. Nothing was changed.") from None
        finally:
            approval.drop()


def _update(checkout: Checkout, interrupts: Interrupts, approval: Approval) -> None:
    uv = find_uv()
    checkout.check()
    installed = service.is_installed(_FOLDER)
    before = Progress(VERSION, running=installed and service.is_running())
    release = find_newer()
    if release is None:
        say(f"Natterpad {VERSION} is the newest version.")
        return
    version = str(release.version)
    say(f"Updating Natterpad {CURRENT} to {version}. What's new: {notes_url(release.version)}")
    checkout.fetch(release.commit)
    install = installed and checkout.changes(*_INSTALLED)
    if install:
        say("This version changes what install.sh sets up, which needs your password.")
        approval.ask(_FOLDER)  # now, so that a refusal changes nothing
    say("Dictation is paused until this is done.")
    with quiet():
        interrupts.hold()  # from here on, something has changed
        checkout.begin(before)
        try:
            checkout.move_to(version, release.commit)
            forget_compiled(_FOLDER)
            with interrupts.allowed():
                run(_FOLDER, uv, "sync", "--locked")
                _check_it_runs(version)
            if install:
                checkout.note(before._replace(install=True))
                with interrupts.allowed():
                    run(_FOLDER, "./install.sh", "--no-start")
                approval.drop()
            if before.running:
                with interrupts.allowed():
                    _start(version)
        except (Exception, KeyboardInterrupt) as err:
            say(f"The update failed: {str(err) or 'it was interrupted'}.")
            go_back(checkout)
            raise UpdateError(f"The update was undone, so you still have Natterpad {CURRENT}.") from err
        checkout.finish()
    say(f"Natterpad is now {version}.")
    if not before.running:
        say("It isn't running as a service from this folder, so start it yourself.")


def _check_it_runs(version: str) -> None:
    found = subprocess.run([_FOLDER / ".venv/bin/python", "-m", "natterpad.cli", "--version"], cwd=_FOLDER,
                           capture_output=True, text=True)
    if found.stdout.strip() != version:
        raise UpdateError("the new version doesn't run")


def _start(version: str) -> None:
    say("Waiting for the new version to be ready. If it has a new speech model, that is downloaded first, "
        "which can take long. Ctrl+C goes back to the old version.")
    service.restart()
    if not service.starts(version, _LONGEST_START):
        raise UpdateError("the new version didn't start. See: journalctl --user -u natterpad")
