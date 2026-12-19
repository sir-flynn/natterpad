"""Draws the toad's throat, which holds the pop-up's microphone and the keypad's battery."""
from PIL import Image, ImageDraw

from ..battery import Battery
from ..battery_monitor import WARN_AT
from ..desktop.artwork import MICROPHONE, Ellipse
from ..desktop.icon import draw_shapes
from ..palette import ALARM, CHARGING, POND, THROAT

PUFFED, RESTING = 92, 64  # across, at 100% scaling
_EDGE = 5
_BATTERY = (28, 14)
_GAP = 3


def draw_throat(heard: bool, battery: Battery | None, edge: str, scale: float) -> Image.Image:
    """Puffed up while a phrase is heard."""
    across = PUFFED if heard else RESTING
    inner = 32 - _EDGE * 64 / across
    image = draw_shapes((Ellipse(32, 32, 32, 32, edge), Ellipse(32, 32, inner, inner, THROAT)), round(across * scale))
    parts = [draw_shapes(MICROPHONE, round((32 if heard else 21) * scale))]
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
