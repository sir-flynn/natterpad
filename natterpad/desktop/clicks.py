"""The parts of the window that do something when they are clicked, and the two tabs, which are on every page."""
from enum import StrEnum
from typing import NamedTuple

from ..palette import POND, QUIET, REED, STRIPE
from .canvas import Canvas

WIDTH, HEIGHT = 940, 652  # of every page, in points
_RIGHT, _TOP, _BOTTOM, _TAB, _RIM = WIDTH - 22, 12, 48, 96, 4

Area = tuple[float, float, float, float]  # left, top, right and bottom


class Page(StrEnum):
    STATS = "stats"
    SETTINGS = "settings"


class Click(NamedTuple):
    """The first part of the action is "page", "set" or "open"."""
    area: Area
    action: tuple[str, ...]


def draw_tabs(canvas: Canvas, current: Page) -> list[Click]:
    left = _RIGHT - len(Page) * _TAB - 2 * _RIM
    canvas.box(left, _TOP, _RIGHT, _BOTTOM, REED, 18)
    clicks = []
    for number, page in enumerate(Page):
        x = left + _RIM + number * _TAB
        area = (x, _TOP + _RIM, x + _TAB, _BOTTOM - _RIM)
        if page is current:
            canvas.box(*area, STRIPE, 14)
        else:
            clicks.append(Click(area, ("page", page)))
        canvas.text(x + _TAB / 2, (_TOP + _BOTTOM) / 2, page.capitalize(), 14, POND if page is current else QUIET,
                    bold=True, align="m")
    return clicks


def find_click(clicks: list[Click], x: float, y: float) -> Click | None:
    return next((click for click in clicks if click.area[0] <= x < click.area[2]
                 and click.area[1] <= y < click.area[3]), None)
