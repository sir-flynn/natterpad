"""Draws the toad's throat, which holds the pop-up's microphone and the keypad's battery."""
from functools import lru_cache

from PIL import Image, ImageDraw

from ..battery import Battery
from ..battery_monitor import WARN_AT
from ..desktop.artwork import MICROPHONE
from ..desktop.icon import draw_shapes
from ..palette import ALARM, CHARGING, POND, THROAT

ACROSS = 64  # at 100% scaling
_EDGE, _SWELL = 5, 1.5
_MICROPHONE = 21
_BATTERY = (28, 14)
_GAP = 3


@lru_cache(maxsize=64)  # it is drawn again for every frame
def draw_throat(battery: Battery | None, edge: str, height: int, scale: float, level: int = 0) -> Image.Image:
    """Round if it is as high as it is wide, and stretched if it is higher. The height is in pixels.

    The level is how loud the voice is, which makes the edge swell.
    """
    smooth = 4
    width = round(ACROSS * scale)
    image = Image.new("RGBA", (width * smooth, height * smooth))
    ImageDraw.Draw(image).rounded_rectangle((0, 0, image.width - 1, image.height - 1), image.width / 2, fill=THROAT,
                                            outline=edge, width=round((_EDGE + _SWELL * level) * scale * smooth))
    image = image.resize((width, height), Image.Resampling.LANCZOS)
    parts = [draw_shapes(MICROPHONE, round(_MICROPHONE * scale))]
    if battery:
        parts.append(_draw_battery(battery, scale))
    gap = round(_GAP * scale)
    top = (image.height - sum(part.height for part in parts) - gap * (len(parts) - 1)) // 2
    for part in parts:
        image.alpha_composite(part, ((image.width - part.width) // 2, top))
        top += part.height + gap
    return image


def _draw_battery(battery: Battery, scale: float) -> Image.Image:
    """An outline filled as far as the battery is. Red when nearly empty, green while charging."""
    smooth = 4 * scale
    image = Image.new("RGBA", tuple(round(side * smooth) for side in _BATTERY))
    draw = ImageDraw.Draw(image)

    def box(*sides: float) -> list[float]:
        return [side * smooth for side in sides]

    low = battery.percent <= WARN_AT[-1] and not battery.charging
    outline = ALARM if low else POND
    draw.rounded_rectangle(box(0, 0, 24.5, 13.5), radius=4 * smooth, outline=outline, width=round(1.5 * smooth))
    draw.rounded_rectangle(box(25.5, 4.5, 27.5, 9), radius=smooth, fill=POND)
    level = CHARGING if battery.charging else outline
    draw.rounded_rectangle(box(3, 3, 3 + max(4, 18.5 * battery.percent / 100), 10.5), radius=1.5 * smooth, fill=level)
    return image.resize(tuple(round(side * scale) for side in _BATTERY), Image.Resampling.LANCZOS)
