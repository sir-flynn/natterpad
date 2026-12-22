"""Draws the settings page of Natterpad's window, and says what a click on each part of it does."""
from typing import NamedTuple

from PIL import Image

from ..palette import GRASS, POND, QUIET, REED, STRIPE, THROAT
from ..settings import SETTINGS, get, overridden
from .artwork import toad
from .canvas import Canvas, Fonts
from .icon import draw_shapes

WIDTH, HEIGHT = 940, 652  # points
_EDGE, _GAP, _PAD = 22, 14, 18
_PANEL = (WIDTH - 2 * _EDGE - _GAP) / 2
_TOP, _HEAD, _ROW = 120, 44, 50
_CHOICE_HEIGHT = 28

Area = tuple[float, float, float, float]  # left, top, right and bottom


class Row(NamedTuple):
    setting: str
    label: str
    hint: str
    choices: tuple[tuple[str, str], ...]  # the value, and what it is called here


class Click(NamedTuple):
    area: Area
    setting: str
    value: str


_SWITCH = (("on", "On"), ("off", "Off"))
_PANELS = (
    ("Typing", (
        Row("display", "Show my words", "first in the pop-up, or at once", (("popup", "Pop-up"), ("live", "As I talk"))),
        Row("correction", "Check each phrase again", "after you let go of the key", _SWITCH),
        Row("email", "Lay out emails", "greeting and sign-off on their own lines", _SWITCH),
        Row("typing-speed", "Typing speed", "fast may lose letters in slow apps", (("normal", "Normal"), ("fast", "Fast"))),
    )),
    ("Keypad", (
        Row("lights", "Lights", "of the keys and the dial", (("on", "On"), ("keys", "When used"), ("off", "Off"))),
        Row("light-level", "Brightness", "max uses more battery", (("low", "Low"), ("high", "High"), ("max", "Max"))),
        Row("talk-light", "Brighter while I talk", "back a minute later", _SWITCH),
        Row("dial", "Dial moves by", "one click to the left or right", (("word", "Word"), ("letter", "Letter"))),
    )),
    ("Natterpad", (
        Row("stats", "Count my words", "numbers only, never the words", _SWITCH),
        Row("updates", "Look for updates", "asks GitHub once a day", _SWITCH),
        Row("gpu-sleep", "Free the GPU after", "minutes without dictation", (("1", "1"), ("5", "5"), ("30", "30"),
                                                                             ("off", "Never"))),
        Row("tray", "Toad in the top bar", "this icon", _SWITCH),
    )),
)


def draw_settings(fonts: Fonts, scale: float) -> tuple[Image.Image, list[Click]]:
    canvas = Canvas(WIDTH, HEIGHT, POND, fonts, scale)
    canvas.picture(_EDGE, 26, draw_shapes(toad(), canvas.px(78)))
    canvas.text(_EDGE + 96, 53, "Settings", 34, THROAT, bold=True)
    canvas.text(_EDGE + 97, 88, "Changes work at once.", 16, QUIET)
    _tabs(canvas)
    clicks: list[Click] = []
    left, top = _EDGE, _TOP
    for number, (title, rows) in enumerate(_PANELS):
        rows = [row for row in rows if row.setting in SETTINGS]
        if number == 2:
            left, top = _EDGE + _PANEL + _GAP, _TOP
        clicks += _panel(canvas, left, top, title, rows)
        top += _HEAD + len(rows) * _ROW + 8 + _GAP
    _keys(canvas, left, top)
    return canvas.image, clicks


def _tabs(canvas: Canvas) -> None:
    right = WIDTH - _EDGE
    canvas.box(right - 196, 34, right, 70, REED, 18)
    canvas.box(right - 100, 38, right - 4, 66, STRIPE, 14)
    canvas.text(right - 148, 52, "Stats", 14, QUIET, bold=True, align="m")
    canvas.text(right - 52, 52, "Settings", 14, POND, bold=True, align="m")


def _panel(canvas: Canvas, left: float, top: float, title: str, rows: list[Row]) -> list[Click]:
    canvas.box(left, top, left + _PANEL, top + _HEAD + len(rows) * _ROW + 8, REED, 12)
    canvas.text(left + _PAD, top + 24, title, 15, THROAT, bold=True)
    clicks: list[Click] = []
    for number, row in enumerate(rows):
        middle = top + _HEAD + (number + 0.5) * _ROW
        canvas.line(left + _PAD, left + _PANEL - _PAD, middle - _ROW / 2, GRASS)
        fixed = overridden(row.setting)
        canvas.text(left + _PAD, middle - 9, row.label, 14, THROAT)
        canvas.text(left + _PAD, middle + 10, "set by an environment variable" if fixed else row.hint, 12, QUIET)
        clicks += _choices(canvas, left + _PANEL - _PAD, middle, row, fixed)
    return clicks


def _choices(canvas: Canvas, right: float, middle: float, row: Row, fixed: bool) -> list[Click]:
    widths = [max(38, 18 + 7.6 * len(name)) for _, name in row.choices]
    x, top, bottom = right - sum(widths), middle - _CHOICE_HEIGHT / 2, middle + _CHOICE_HEIGHT / 2
    canvas.box(x - 2, top - 2, right + 2, bottom + 2, POND, 16)
    clicks: list[Click] = []
    for (value, name), width in zip(row.choices, widths):
        chosen = value == get(row.setting)
        if chosen:
            canvas.box(x, top, x + width, bottom, QUIET if fixed else STRIPE, 14)
        elif not fixed:
            clicks.append(Click((x, top, x + width, bottom), row.setting, value))
        canvas.text(x + width / 2, middle, name, 13, POND if chosen else QUIET, bold=chosen, align="m")
        x += width
    return clicks


def _keys(canvas: Canvas, left: float, top: float) -> None:
    canvas.box(left, top, left + _PANEL, top + 144, REED, 12)
    canvas.text(left + _PAD, top + 24, "More", 15, THROAT, bold=True)
    for number, (label, value) in enumerate((("Hold to talk", get("talk-key")), ("Delete the last word", get("cancel-key")))):
        middle = top + 58 + number * 28
        canvas.line(left + _PAD, left + _PANEL - _PAD, middle - 14, GRASS)
        canvas.text(left + _PAD, middle, label, 14, THROAT)
        canvas.text(left + _PANEL - _PAD, middle, value, 14, THROAT, bold=True, align="r")
    for x, name in ((left + _PAD, "Edit my names"), (left + _PAD + 146, "All settings")):
        canvas.box(x, top + 106, x + 134, top + 134, GRASS, 14)
        canvas.text(x + 67, top + 120, name, 13, THROAT, bold=True, align="m")
