"""The parts of the window that do something when they are clicked, and the tabs, which are on every page."""
from enum import StrEnum
from typing import NamedTuple

from ..palette import POND, QUIET, REED, STRIPE
from .canvas import Canvas
from .cog import draw_cog

WIDTH, HEIGHT = 940, 652  # of every page, in points
_RIGHT, _TOP, _BOTTOM, _TAB, _RIM = WIDTH - 22, 12, 48, 108, 4
_COG = 16

Area = tuple[float, float, float, float]  # left, top, right and bottom


class Page(StrEnum):
    STATS = "stats"
    MIND = "mind"
    SETTINGS = "settings"
    QUESTION = "question"  # which has no tab, as it is asked only once
    NAMES = "names"  # nor has this, with every question about names and styles
    MICROPHONES = "microphones"  # nor this, which is opened from the settings


_TABS = (Page.STATS, Page.MIND, Page.SETTINGS)


class Click(NamedTuple):
    """The first part of the action is "page", "set", "typing", "ask", "feel", "answer", "suggestion",
    "microphone" or "open".
    The window itself does "ask": it lets the user type what belongs there.
    """
    area: Area
    action: tuple[str, ...]


def draw_tabs(canvas: Canvas, current: Page) -> list[Click]:
    left = _RIGHT - len(_TABS) * _TAB - 2 * _RIM
    canvas.box(left, _TOP, _RIGHT, _BOTTOM, REED, 18)
    clicks = []
    for number, page in enumerate(_TABS):
        x = left + _RIM + number * _TAB
        area = (x, _TOP + _RIM, x + _TAB, _BOTTOM - _RIM)
        if page is current:
            canvas.box(*area, STRIPE, 14)
        else:
            clicks.append(Click(area, ("page", page)))
        colour, middle = POND if page is current else QUIET, (_TOP + _BOTTOM) / 2
        if page is Page.SETTINGS:
            canvas.picture(x + 12, middle - _COG / 2, draw_cog(canvas.px(_COG), colour))
            canvas.text(x + 34, middle, "Settings", 14, colour, bold=True)
        else:
            canvas.text(x + _TAB / 2, middle, page.capitalize(), 14, colour, bold=True, align="m")
    return clicks


def find_click(clicks: list[Click], x: float, y: float) -> Click | None:
    return next((click for click in clicks if click.area[0] <= x < click.area[2]
                 and click.area[1] <= y < click.area[3]), None)
