"""The toad in the top bar, or near the clock: what it shows, and what its menu does. See tray_icon.py."""
import base64
import json
import logging
import threading
from collections.abc import Callable

from PIL import Image

from ..desktop.icon import draw_icon
from ..desktop.look import Look
from ..settings import is_on
from .helper import Helper, script
from .tray_actions import act
from .tray_state import Item, State

log = logging.getLogger(__name__)

_SIZES = (16, 32, 48)


class HelperTray(Helper):
    """Nothing here waits or raises, as dictation must go on."""

    def __init__(self, state: State, say: Callable[[str], None],
                 command: tuple[str, ...] = script("tray_icon.py")) -> None:
        """say tells the user something."""
        self._state = state
        self._say = say
        self._wait_until_idle: Callable[[], None] = lambda: None
        self._running: set[Item] = set()
        self._changing = threading.Lock()
        self._pictures = {look: _pictures(look) for look in Look}
        super().__init__("tray icon", command, self._chosen)
        self.follow_setting()

    def change(self, **news: object) -> None:
        """Takes new values for the fields of State."""
        with self._changing:
            state = self._state._replace(**news)
            if state == self._state:
                return
            self._state = state
            if is_on("tray"):
                self.send(self._message())

    def follow_setting(self) -> bool:
        """Show or remove the icon."""
        with self._changing:
            self.send(self._message() if is_on("tray") else {})
        return True

    def speak_after(self, wait_until_idle: Callable[[], None]) -> None:
        """What the menu has to say would replace the words of a phrase in the pop-up. Before this, there are none."""
        self._wait_until_idle = wait_until_idle

    def _message(self) -> dict:
        look, status = self._state.status()
        return {"status": status, "pictures": self._pictures[look], "menu": self._state.menu()}

    def _chosen(self, line: str) -> None:
        """Each on a thread of its own, because some wait for a program to finish. Until then, it isn't run again."""
        try:
            choice = json.loads(line)
            item, token = Item(choice["item"]), str(choice["token"])
        except (ValueError, TypeError, KeyError):
            log.warning("the tray icon sent something else than a choice")
            return
        if item not in self._running:
            self._running.add(item)
            threading.Thread(target=self._act, args=(item, token), name="menu action", daemon=True).start()

    def _act(self, item: Item, token: str) -> None:
        try:
            act(item, token, self._state, self.change, self._say_between_phrases)
        finally:
            self._running.discard(item)

    def _say_between_phrases(self, text: str) -> None:
        self._wait_until_idle()
        self._say(text)


def _pictures(look: Look) -> list[tuple[int, str]]:
    """In each size: rows of pixels from the top, each one alpha, red, green and blue."""
    icon = draw_icon(look)
    pictures = []
    for size in _SIZES:
        red, green, blue, alpha = icon.resize((size, size), Image.Resampling.LANCZOS).split()
        pixels = Image.merge("RGBA", (alpha, red, green, blue)).tobytes()
        pictures.append((size, base64.b64encode(pixels).decode()))
    return pictures
