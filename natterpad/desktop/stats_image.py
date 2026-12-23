"""Draws the stats window as a picture, in the colours of the README's artwork."""
from datetime import date

from PIL import Image

from .. import facts
from ..palette import GRASS, LEAF, POND, QUIET, REED, STRIPE, THROAT
from ..summary import total
from .artwork import toad
from .canvas import Canvas, Fonts
from .clicks import HEIGHT, WIDTH, Area
from .icon import draw_shapes
from .pace_image import draw_pace

_EDGE, _GAP, _PAD = 22, 14, 18
_PANEL = (WIDTH - 2 * _EDGE - _GAP) / 2
_LEFT, _RIGHT = _EDGE, _EDGE + _PANEL + _GAP
_HEADER = 22  # points above it, beside the tabs
_UPPER, _UPPER_HEIGHT = 156, 246
_LOWER, _LOWER_HEIGHT = _UPPER + _UPPER_HEIGHT + _GAP, 188
_TITLE = 24  # from the top of a panel to the middle of its title
_TEXT, _SMALL = 14, 12
_SPEEDS = (80, 114)  # the middle of each row
_WEEK_TOP, _HOURS_TOP = _UPPER + 68, _LOWER + 64  # of the tallest column
_WEEK_BASE, _HOURS_BASE = _UPPER + _UPPER_HEIGHT - 36, _LOWER + _LOWER_HEIGHT - 34


def _column_areas(panel: float, top: float, base: float, count: int) -> list[Area]:
    """Each column's share of the panel, with the number above it and the name below."""
    step = (_PANEL - 2 * _PAD) / count
    return [(panel + _PAD + number * step, top - 22, panel + _PAD + (number + 1) * step, base + 26)
            for number in range(count)]


SPEED_ROWS: list[Area] = [(_RIGHT, middle - 17, WIDTH - _EDGE, middle + 17) for middle in _SPEEDS]
WEEK_COLUMNS = _column_areas(_RIGHT, _WEEK_TOP, _WEEK_BASE, 7)
HOUR_COLUMNS = _column_areas(_LEFT, _HOURS_TOP, _HOURS_BASE, 24)


def draw_stats(data: dict, today: date, fonts: Fonts, scale: float) -> Image.Image:
    days, wpm = data["days"], data["wpm"]
    if not days:
        return draw_message("No stats yet", "Hold your talk key and say something, then look here again.", fonts, scale)
    canvas = Canvas(WIDTH, HEIGHT, POND, fonts, scale)
    everything = total(days)
    _header(canvas, *facts.headline(everything, wpm))
    _speeds(canvas, facts.speeds(everything, wpm))
    _totals(canvas, facts.totals(days, today, wpm))
    if pace := data.get("pace"):
        _panel(canvas, _RIGHT, _UPPER, _UPPER_HEIGHT, "Right now")
        draw_pace(canvas, (_RIGHT, _UPPER, _RIGHT + _PANEL, _UPPER + _UPPER_HEIGHT), pace, data["usual"], wpm)
    else:
        _week(canvas, facts.week(days, today))
    _hours(canvas, data["hours"])
    _panel(canvas, _RIGHT, _LOWER, _LOWER_HEIGHT)
    _facts(canvas, _RIGHT + _PAD, 164, "Phrases", facts.phrases(everything))
    _facts(canvas, _RIGHT + _PAD + 180, _PANEL - 2 * _PAD - 180, "Habits", facts.habits(data, today))
    canvas.text(_EDGE, HEIGHT - 17, f"Time saved assumes you type {wpm} words a minute.", _SMALL, QUIET)
    return canvas.image


def draw_message(title: str, text: str, fonts: Fonts, scale: float) -> Image.Image:
    canvas = Canvas(WIDTH, HEIGHT, POND, fonts, scale)
    canvas.picture((WIDTH - 180) / 2, 130, draw_shapes(toad(), canvas.px(180)))
    canvas.text(WIDTH / 2, 356, title, 30, THROAT, bold=True, align="m")
    canvas.text(WIDTH / 2, 396, text, 16, QUIET, align="m")
    return canvas.image


def _header(canvas: Canvas, saved: str, rest: str) -> None:
    canvas.picture(_EDGE, _HEADER + 18, draw_shapes(toad(), canvas.px(78)))
    canvas.text(_EDGE + 96, _HEADER + 45, saved, 34, THROAT, bold=True)
    canvas.text(_EDGE + 97, _HEADER + 80, rest, 16, QUIET)


def _speeds(canvas: Canvas, speeds: list[tuple[str, float]]) -> None:
    most = max(value for _, value in speeds)
    left = _RIGHT + 70
    for middle, colour, (label, value) in zip(_SPEEDS, (STRIPE, LEAF), speeds):
        canvas.text(_RIGHT, middle, label, _TEXT, QUIET)
        end = left + max(4, value / most * 284)
        canvas.box(left, middle - 9, end, middle + 9, colour, 4, square_side="left")
        canvas.text(end + 10, middle, f"{value:,.0f} wpm", _TEXT, THROAT, bold=True)


def _panel(canvas: Canvas, left: float, top: float, height: float, title: str = "") -> None:
    canvas.box(left, top, left + _PANEL, top + height, REED, 12)
    canvas.text(left + _PAD, top + _TITLE, title, 15, THROAT, bold=True)


def _totals(canvas: Canvas, rows: list[facts.Totals]) -> None:
    _panel(canvas, _LEFT, _UPPER, _UPPER_HEIGHT, "Totals")
    ends = [_LEFT + _PANEL - _PAD - before for before in (180, 90, 0)]
    for end, name in zip(ends, ("Today", "7 days", "All time")):
        canvas.text(end, _UPPER + _TITLE, name, _SMALL, QUIET, align="r")
    for number, (label, *values) in enumerate(rows):
        middle = _UPPER + 57 + number * 28
        canvas.line(_LEFT + _PAD, _LEFT + _PANEL - _PAD, middle - 14, GRASS)
        canvas.text(_LEFT + _PAD, middle, label, _TEXT, QUIET)
        for end, value in zip(ends, values):
            canvas.text(end, middle, value, _TEXT, THROAT, bold=end == ends[-1], align="r")


def _week(canvas: Canvas, days: list[tuple[date, int]]) -> None:
    _panel(canvas, _RIGHT, _UPPER, _UPPER_HEIGHT, "Words in the last 7 days")
    names = [f"{day:%a} {day.day}" for day, _ in days]
    _columns(canvas, WEEK_COLUMNS, _WEEK_TOP, _WEEK_BASE, [words for _, words in days], 40, marked=len(days) - 1,
             values=range(len(days)), names=dict(enumerate([*names[:-1], "Today"])))


def _hours(canvas: Canvas, hours: list[int]) -> None:
    _panel(canvas, _LEFT, _LOWER, _LOWER_HEIGHT, "Words by hour of the day")
    busiest = hours.index(max(hours))
    _columns(canvas, HOUR_COLUMNS, _HOURS_TOP, _HOURS_BASE, hours, 12, marked=busiest, values=(busiest,),
             names={hour: f"{hour:02}" for hour in range(0, 24, 3)})


def _columns(canvas: Canvas, areas: list[Area], top: float, bottom: float, counts: list[int], thick: float,
             marked: int, values: range | tuple[int, ...], names: dict[int, str]) -> None:
    """A column for each count, one of them in yellow. values are the columns that show their count."""
    most = max(counts)
    canvas.line(areas[0][0], areas[-1][2], bottom, GRASS)
    for number, (count, (left, _, right, _)) in enumerate(zip(counts, areas)):
        middle = (left + right) / 2
        height = max(3, count / most * (bottom - top)) if count else 0
        if count:
            canvas.box(middle - thick / 2, bottom - height, middle + thick / 2, bottom,
                       STRIPE if number == marked else LEAF, 4, square_side="bottom")
        if number in values:
            canvas.text(middle, bottom - height - 11, f"{count:,}", _SMALL, THROAT if count else QUIET, bold=True,
                        align="m")
        if number in names:
            canvas.text(middle, bottom + 16, names[number], _SMALL, QUIET, align="m")


def _facts(canvas: Canvas, left: float, width: float, title: str, rows: list[facts.Fact]) -> None:
    canvas.text(left, _LOWER + _TITLE, title, 15, THROAT, bold=True)
    for number, (label, value) in enumerate(rows):
        middle = _LOWER + 57 + number * 27
        canvas.line(left, left + width, middle - 13.5, GRASS)
        canvas.text(left, middle, label, 13, QUIET)
        canvas.text(left + width, middle, value, 13, THROAT, bold=True, align="r")
