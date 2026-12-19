"""Draws the microphone and the keypad's battery for the pop-up."""
from PIL import Image, ImageDraw

from ..battery import Battery
from ..battery_monitor import WARN_AT
from ..desktop.artwork import microphone
from ..desktop.icon import draw_shapes
from ..palette import ALARM, CHARGING, POND, STRIPE, THROAT

WIDTH = 28  # at 100% scaling
_MICROPHONE, _BATTERY_HEIGHT, _GAP = 20, 14, 4


def draw_icons(listening: bool, battery: Battery | None, scale: float) -> Image.Image:
    """The microphone, yellow while it listens, above the battery."""
    parts = [draw_shapes(microphone(STRIPE if listening else THROAT), round(_MICROPHONE * scale))]
    if battery:
        parts.append(_draw_battery(battery, scale))
    gap = round(_GAP * scale)
    image = Image.new("RGBA", (round(WIDTH * scale), sum(part.height for part in parts) + gap * (len(parts) - 1)))
    top = 0
    for part in parts:
        image.alpha_composite(part, ((image.width - part.width) // 2, top))
        top += part.height + gap
    return image


def _draw_battery(battery: Battery, scale: float) -> Image.Image:
    """Filled as far as the battery is. Red when nearly empty, green while charging."""
    smooth = 4 * scale
    image = Image.new("RGBA", (round(WIDTH * smooth), round(_BATTERY_HEIGHT * smooth)))
    draw = ImageDraw.Draw(image)

    def box(*sides: float) -> list[float]:
        return [side * smooth for side in sides]

    low = battery.percent <= WARN_AT[-1]
    draw.rounded_rectangle(box(0, 0, 24.5, 13.5), radius=4 * smooth, fill=THROAT)
    draw.rounded_rectangle(box(25.5, 4.5, 27.5, 9), radius=smooth, fill=THROAT)
    level = CHARGING if battery.charging else ALARM if low else POND
    draw.rounded_rectangle(box(3, 3, 3 + max(4, 18.5 * battery.percent / 100), 10.5), radius=1.5 * smooth, fill=level)
    return image.resize((round(WIDTH * scale), round(_BATTERY_HEIGHT * scale)), Image.Resampling.LANCZOS)
