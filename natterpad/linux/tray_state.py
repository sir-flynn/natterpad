"""What the tray icon knows, and how that is shown. Never any dictated words."""
from enum import StrEnum
from typing import NamedTuple

from ..battery import Battery
from ..desktop.look import Look, with_battery
from ..version import Version


class Item(StrEnum):
    """What can be chosen from the menu."""
    UPDATE = "update"
    NEWS = "news"
    NAMES = "names"
    STATS = "stats"
    SETTINGS = "settings"
    LOG = "log"
    RESTART = "restart"
    QUIT = "quit"


class Row(NamedTuple):
    """One line of the menu. Without an item it can't be chosen, and without a label it is a separator."""
    label: str = ""
    item: Item | None = None
    visible: bool = True


class State(NamedTuple):
    is_service: bool = True  # or else it was started by hand
    loading: str = "Loading the speech model"  # empty once that is done
    ready: str = "Ready"
    keypad: bool = False  # it is there
    keyboard_key: str = ""  # the desktop's name for the one that uses another microphone, while that works
    listening: bool = False
    microphone: str = ""  # the one that listens, if it isn't the keypad's
    problem: str = ""  # stays on show until the next key press
    battery: Battery | None = None
    update: Version | None = None
    checking: bool = False  # for an update
    suggestions: int = 0  # about names and styles, that wait for an answer

    def status(self) -> tuple[Look, str]:
        if self.problem:
            return Look.PROBLEM, self.problem
        if self.listening:
            return Look.LISTENING, f"Listening: {self.microphone}" if self.microphone else "Listening"
        if self.loading:
            return Look.BUSY, self.loading
        if self.keyboard_key and not self.keypad:
            return Look.READY, f"{self.ready}. Hold {self.keyboard_key} to talk"
        if not self.keypad:
            return Look.BUSY, "Waiting for the keypad"
        return with_battery(Look.READY, self.battery), self.ready

    def menu(self) -> tuple[Row, ...]:
        """Always the same rows in the same places, so that an open menu can follow a change."""
        update = f"Update to {self.update}" if self.update else "Check for updates"
        return (
            Row(self.status()[1]),
            Row(f"Keypad battery: {self.battery}", visible=self.battery is not None),
            Row("Checking for updates…") if self.checking else Row(update, Item.UPDATE),
            Row(f"What's new in {self.update}", Item.NEWS, visible=self.update is not None),
            Row(f"Answer a question ({self.suggestions})…", Item.NAMES, visible=self.suggestions > 0),
            Row(),
            Row("Stats", Item.STATS),
            Row("Settings", Item.SETTINGS),
            Row("Open log", Item.LOG, visible=self.is_service),
            Row("Restart", Item.RESTART, visible=self.is_service),
            Row("Quit", Item.QUIT),
        )
