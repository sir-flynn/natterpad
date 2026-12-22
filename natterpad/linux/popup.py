"""Sends the pop-up's window what to show. The window itself is in popup_window.py."""
import base64
import io
from functools import lru_cache

from PIL import Image

from ..battery import Battery
from ..desktop.battery_image import draw_battery
from ..popup import View
from .helper import Helper, script

_SHARP = 3  # pixels to a point, enough for any screen


class HelperPopup(Helper):
    def __init__(self, command: tuple[str, ...] = script("popup_window.py")) -> None:
        self.battery: Battery | None = None
        self._level = 0
        super().__init__("pop-up", command)

    def show(self, view: View) -> None:
        battery = self.battery
        self.send({"cards": view.cards, "listening": view.listening, "seconds": view.seconds, "hop": view.hop,
                   "battery": (battery_picture(battery), battery.time_left) if battery else None})

    def hide(self) -> None:
        self.send({})

    def hear(self, level: int) -> None:
        if level != self._level:
            self._level = level
            self.send({"level": level})


@lru_cache(maxsize=1)  # it is sent with every word
def battery_picture(battery: Battery) -> str:
    """A PNG file in base64. It is square, as GTK expects of an icon."""
    drawn = draw_battery(battery, _SHARP)
    square = Image.new("RGBA", (drawn.width, drawn.width))
    square.paste(drawn, (0, (drawn.width - drawn.height) // 2))
    data = io.BytesIO()
    square.save(data, "PNG")
    return base64.b64encode(data.getvalue()).decode()
