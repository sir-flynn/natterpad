"""The details that appear when the pointer is over a part of the stats window."""
from datetime import date
from typing import NamedTuple

from PIL import Image

from .. import facts
from ..palette import POND, THROAT, TOAD
from ..summary import total
from .canvas import Canvas, Fonts
from .clicks import HEIGHT, WIDTH, Area
from .stats_image import HOUR_COLUMNS, SPEED_ROWS, WEEK_COLUMNS

_WIDE, _PAD, _TITLE, _ROW, _AWAY = 222, 14, 30, 23, 8  # points
_BOTTOM = 8


class Tip(NamedTuple):
    """Everything is in the pixels of the stats picture."""
    area: tuple[int, int, int, int]  # left, top, right and bottom of what it is about
    corner: tuple[int, int]
    picture: Image.Image  # with clear corners


def draw_tips(data: dict, today: date, fonts: Fonts, scale: float) -> list[Tip]:
    days, hours, wpm = data["days"], data["hours"], data["wpm"]
    if not days:
        return []
    details = [*zip(SPEED_ROWS, facts.speed_details(total(days), wpm))]
    if not data.get("pace"):  # those of the columns take longest to draw, which would hold up the graph
        details += [
            *zip(WEEK_COLUMNS, (facts.day_details(days, day, wpm) for day, _ in facts.week(days, today))),
            *zip(HOUR_COLUMNS, (facts.hour_details(hours, hour) for hour in range(24))),
        ]
    return [_draw_tip(area, detail, fonts, scale) for area, detail in details]


def find_tip(tips: list[Tip], x: float, y: float) -> Tip | None:
    return next((tip for tip in tips if tip.area[0] <= x < tip.area[2] and tip.area[1] <= y < tip.area[3]), None)


def _draw_tip(area: Area, detail: facts.Detail, fonts: Fonts, scale: float) -> Tip:
    title, rows = detail
    height = _TITLE + len(rows) * _ROW + _BOTTOM
    canvas = Canvas(_WIDE, height, None, fonts, scale)
    canvas.box(0, 0, _WIDE, height, THROAT, 9)
    canvas.text(_PAD, _TITLE / 2 + 3, title, 14, POND, bold=True)
    for number, (label, value) in enumerate(rows):
        middle = _TITLE + (number + 0.5) * _ROW + 1
        canvas.text(_PAD, middle, label, 13, TOAD)
        canvas.text(_WIDE - _PAD, middle, value, 13, POND, bold=True, align="r")
    corner = _place(area, height)
    return Tip(tuple(canvas.px(edge) for edge in area), (canvas.px(corner[0]), canvas.px(corner[1])), canvas.image)


def _place(area: Area, height: float) -> tuple[float, float]:
    """Beside a column, or under both speeds, so that what it is about can still be seen."""
    left, top, right, bottom = area
    if right - left > _WIDE:
        return left, SPEED_ROWS[-1][3]
    x = right + _AWAY if right + _AWAY + _WIDE < WIDTH - _AWAY else left - _AWAY - _WIDE
    return x, min((top + bottom - height) / 2, HEIGHT - _AWAY - height)
