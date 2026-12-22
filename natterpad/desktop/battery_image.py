"""Draws the keypad's battery for the pop-up."""
from PIL import Image, ImageDraw

from ..battery import Battery
from ..palette import ALARM, CHARGING, POND, STRIPE
from .artwork import bolt
from .icon import draw_shapes

SIZE = (28, 14)  # points
_SMOOTH = 4
_BOLT = 17


def draw_battery(battery: Battery, scale: float) -> Image.Image:
    """An outline filled as far as the battery is. Red when low, and green with a bolt while charging."""
    smooth = _SMOOTH * scale
    image = Image.new("RGBA", tuple(round(side * smooth) for side in SIZE))
    draw = ImageDraw.Draw(image)

    def box(*sides: float) -> list[float]:
        return [side * smooth for side in sides]

    outline = ALARM if battery.low else POND
    draw.rounded_rectangle(box(0, 0, 24.5, 13.5), radius=4 * smooth, outline=outline, width=round(1.5 * smooth))
    draw.rounded_rectangle(box(25.5, 4.5, 27.5, 9), radius=smooth, fill=POND)
    level = CHARGING if battery.charging else outline
    draw.rounded_rectangle(box(3, 3, 3 + max(4, 18.5 * battery.percent / 100), 10.5), radius=1.5 * smooth, fill=level)
    if battery.charging:
        side = round(_BOLT * smooth)
        image.alpha_composite(draw_shapes(bolt(STRIPE, POND), side, smooth=1),
                              (round(12.2 * smooth - side / 2), max(0, round(6.9 * smooth - side / 2))))
    return image.resize(tuple(round(side * scale) for side in SIZE), Image.Resampling.LANCZOS)
