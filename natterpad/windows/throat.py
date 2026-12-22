"""Draws the toad's throat, which holds the pop-up's microphone and the keypad's battery."""
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from ..battery import Battery
from ..desktop.artwork import MICROPHONE
from ..desktop.battery_image import draw_battery
from ..desktop.icon import draw_shapes
from ..palette import POND, THROAT

ACROSS = 64  # at 100% scaling
_EDGE, _SWELL = 5, 1.5
_MICROPHONE, _GAP = 21, 3
_SMALL_MICROPHONE, _SMALL_GAP = 15, 2  # to leave room for the time
_TIME = 10


@lru_cache(maxsize=64)  # it is drawn again for every frame
def draw_throat(battery: Battery | None, edge: str, height: int, scale: float, font_path: str,
                level: int = 0) -> Image.Image:
    """Round if it is as high as it is wide, and stretched if it is higher. The height is in pixels.

    The level is how loud the voice is, which makes the edge swell.
    """
    smooth = 4
    width = round(ACROSS * scale)
    image = Image.new("RGBA", (width * smooth, height * smooth))
    ImageDraw.Draw(image).rounded_rectangle((0, 0, image.width - 1, image.height - 1), image.width / 2, fill=THROAT,
                                            outline=edge, width=round((_EDGE + _SWELL * level) * scale * smooth))
    image = image.resize((width, height), Image.Resampling.LANCZOS)
    time_left = battery.time_left if battery else ""
    parts = [draw_shapes(MICROPHONE, round((_SMALL_MICROPHONE if time_left else _MICROPHONE) * scale))]
    if battery:
        parts.append(draw_battery(battery, scale))
    if time_left:
        parts.append(_draw_time(time_left, font_path, scale))
    gap = round((_SMALL_GAP if time_left else _GAP) * scale)
    top = (image.height - sum(part.height for part in parts) - gap * (len(parts) - 1)) // 2
    for part in parts:
        image.alpha_composite(part, ((image.width - part.width) // 2, top))
        top += part.height + gap
    return image


def _draw_time(text: str, font_path: str, scale: float) -> Image.Image:
    font = ImageFont.truetype(font_path, round(_TIME * scale))
    image = Image.new("RGBA", (round(font.getlength(text)) + 1, round(0.8 * _TIME * scale)))
    ImageDraw.Draw(image).text((image.width / 2, image.height), text, font=font, fill=POND, anchor="ms")
    return image
