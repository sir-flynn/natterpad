"""Shows a notification. macOS lists it under Script Editor, as apps need their own permission to send any."""
import logging
import subprocess

log = logging.getLogger(__name__)

_SHOW = """on run argv
display notification (item 1 of argv) with title "Natterpad"
end run"""


def notify(text: str) -> None:
    result = subprocess.run(["/usr/bin/osascript", "-", text], input=_SHOW, capture_output=True, text=True)
    if result.returncode:
        log.info("no notification could be shown")
