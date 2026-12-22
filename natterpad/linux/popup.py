"""Sends the pop-up's window what to show. The window itself is in popup_window.py."""
from ..battery import Battery
from ..popup import View
from .helper import Helper, script


class HelperPopup(Helper):
    def __init__(self, command: tuple[str, ...] = script("popup_window.py")) -> None:
        self.battery: Battery | None = None
        self._level = 0
        super().__init__("pop-up", command)

    def show(self, view: View) -> None:
        self.send({"cards": view.cards, "listening": view.listening, "seconds": view.seconds, "hop": view.hop,
                   "battery": self.battery})

    def hide(self) -> None:
        self.send({})

    def hear(self, level: int) -> None:
        if level != self._level:
            self._level = level
            self.send({"level": level})
