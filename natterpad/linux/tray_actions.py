"""What each item of the tray menu does."""
import logging
import os
import signal
from collections.abc import Callable

from ..names import create_names_file
from ..updates.errors import UpdateError
from ..updates.manifest import notes_url
from ..updates.releases import find_newer
from . import programs, service
from .tray_state import Item, State

log = logging.getLogger(__name__)


def act(item: Item, token: str, state: State, change: Callable[..., None], say: Callable[[str], None]) -> None:
    """token lets the program that is opened come to the front."""
    try:
        match item:
            case Item.UPDATE if state.update:
                programs.open_command("update", token)
            case Item.UPDATE:
                _check(change, say)
            case Item.NEWS if state.update:
                programs.open_file(notes_url(state.update), token)
            case Item.STATS | Item.SETTINGS:
                programs.open_window(item, token)
            case Item.ALL_SETTINGS:
                programs.open_command("settings", token, stay=True)
            case Item.NAMES:
                programs.open_file(str(create_names_file()), token)
            case Item.LOG:
                programs.open_log(token)
            case Item.RESTART:
                service.restart()
            case Item.QUIT if state.is_service:
                service.stop()
            case Item.QUIT:
                os.kill(os.getpid(), signal.SIGTERM)
    except (OSError, UpdateError) as err:
        log.warning("the menu's %s failed: %s", item, err)
        say(str(err))


def _check(change: Callable[..., None], say: Callable[[str], None]) -> None:
    """Installs nothing. If there is a new version, the menu offers it."""
    change(checking=True)
    try:
        release = find_newer()
    finally:
        change(checking=False)
    if release:
        change(update=release.version)
        say(f"Natterpad {release.version} is available. To install it, click the toad and choose Update.")
    else:
        say("You already have the newest version of Natterpad.")
