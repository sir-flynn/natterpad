"""Draws the pop-up as a picture, in the colours of the README's artwork."""
from PIL import Image, ImageDraw, ImageFont

from ..battery import Battery
from ..battery_monitor import WARN_AT
from ..desktop.icon import AMBER, TEAL, draw_icon
from ..popup import Card, View

_WHITE, _QUIET, _LOW, _CHARGING = "#edf5f7", "#8ba3a7", "#ff6b5e", "#7bd88f"
_WIDTH, _PADDING, _KEY, _GAP, _FONT, _LINE, _RADIUS = 680, 16, 40, 16, 19, 27, 16  # at 100% scaling
_BATTERY_SPACE, _BETWEEN = 22, 8


def draw_popup(view: View, battery: Battery | None, font_path: str, scale: float) -> Image.Image:
    """Every phrase on its own panel, the newest at the top and the battery on the oldest."""
    font = ImageFont.truetype(font_path, round(_FONT * scale))
    oldest, *newer = view.cards
    panels = [*(_draw_card(card, None, font, scale) for card in reversed(newer)),
              _draw_card(oldest, battery, font, scale)]
    gap = round(_BETWEEN * scale)
    image = Image.new("RGBA", (panels[0].width, sum(panel.height + gap for panel in panels) - gap))
    top = 0
    for panel in panels:
        image.paste(panel, (0, top))
        top += panel.height + gap
    return image


def _draw_card(card: Card, battery: Battery | None, font: ImageFont.FreeTypeFont, scale: float) -> Image.Image:
    def px(size: float) -> int:
        return round(size * scale)

    left = _PADDING + _KEY + _GAP
    lines = _wrap(card, font, px(_WIDTH - left - _PADDING))
    text_height = len(lines) * _LINE
    height = max(_KEY + (_BATTERY_SPACE if battery else 0), text_height) + 2 * _PADDING
    image = _panel(px(_WIDTH), px(height), px(_RADIUS))
    key = draw_icon(AMBER, TEAL).resize((px(_KEY), px(_KEY)), Image.Resampling.LANCZOS)
    image.alpha_composite(key, (px(_PADDING), px(_PADDING)))
    if battery:
        picture = _draw_battery(battery, scale)
        image.alpha_composite(picture, (px(_PADDING + _KEY / 2) - picture.width // 2, px(_PADDING + _KEY + 8)))
    draw = ImageDraw.Draw(image)
    top = (height - text_height) / 2
    for number, line in enumerate(lines):
        x, middle = float(px(left)), px(top + (number + 0.5) * _LINE)
        for text, corrected in line:
            end = x + font.getlength(text)
            if corrected:
                draw.rectangle((x, middle - px(_LINE / 2 - 1), end, middle + px(_LINE / 2 - 2)), fill=AMBER)
            colour = TEAL if corrected else _WHITE if card else _QUIET
            draw.text((x, middle), text, font=font, fill=colour, anchor="lm")
            x = end
    return image


def _draw_battery(battery: Battery, scale: float) -> Image.Image:
    """An outline filled as far as the battery is. Red when nearly empty, green while charging."""
    smooth = 4 * scale
    image = Image.new("RGBA", (round(28 * smooth), round(14 * smooth)))
    draw = ImageDraw.Draw(image)

    def box(*sides: float) -> list[float]:
        return [side * smooth for side in sides]

    draw.rounded_rectangle(box(0, 0, 24.5, 13.5), radius=4 * smooth, outline=_QUIET, width=round(1.5 * smooth))
    draw.rounded_rectangle(box(25.5, 4.5, 27.5, 9), radius=smooth, fill=_QUIET)
    colour = _CHARGING if battery.charging else _LOW if battery.percent <= WARN_AT[-1] else _WHITE
    draw.rounded_rectangle(box(3, 3, 3 + max(2, 18.5 * battery.percent / 100), 10.5), radius=1.5 * smooth, fill=colour)
    return image.resize((round(28 * scale), round(14 * scale)), Image.Resampling.LANCZOS)


def _wrap(card: Card, font: ImageFont.FreeTypeFont, width: int) -> list[list[tuple[str, bool]]]:
    """Break the text into lines at spaces. Each line is a list of pieces."""
    lines: list[list[tuple[str, bool]]] = [[]]
    used = 0.0
    for text, corrected in card or (("Listening…", False),):
        for piece in text.replace(" ", "\0 \0").split("\0"):
            size = font.getlength(piece)
            if used + size > width and lines[-1]:
                lines.append([])
                used = 0.0
            if piece and (piece != " " or lines[-1]):
                lines[-1].append((piece, corrected))
                used += size
    return lines


def _panel(width: int, height: int, radius: int) -> Image.Image:
    smooth = 4
    mask = Image.new("L", (width * smooth, height * smooth))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, mask.width - 1, mask.height - 1), radius * smooth, fill=255)
    panel = Image.new("RGBA", (width, height), TEAL)
    panel.putalpha(mask.resize((width, height), Image.Resampling.LANCZOS))
    return panel
