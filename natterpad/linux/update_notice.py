"""Tells a Linux user that there is a new version."""
import logging
import subprocess

from ..popup import notice
from ..updates.manifest import notes_url
from ..version import Version
from .popup import HelperPopup

log = logging.getLogger(__name__)


def tell(popup: HelperPopup, version: Version) -> None:
    text = (f"Natterpad {version} is available. To install it, run natterpad update in a terminal. "
            f"What's new: {notes_url(version).removeprefix('https://')}")
    log.info(text)
    if popup.start():
        popup.show(notice(text))
        return
    try:
        subprocess.run(["notify-send", "Natterpad", text], timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        log.info("no notification could be shown")
