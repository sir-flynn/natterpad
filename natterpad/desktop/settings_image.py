"""Draws the settings page of Natterpad's window, and says what a click on each part of it does."""
from typing import NamedTuple

from PIL import Image

from ..palette import GRASS, POND, QUIET, REED, STRIPE, THROAT
from ..settings import SETTINGS, get, overridden
from ..version import VERSION
from .artwork import toad
from .canvas import Canvas, Fonts
from .clicks import HEIGHT, WIDTH, Click
from .icon import draw_shapes
from .typing_speed import draw_typing_speed, typing_speed

_EDGE, _GAP, _PAD = 22, 14, 18
_PANEL = (WIDTH - 2 * _EDGE - _GAP) / 2
_TOP, _HEAD, _ROW = 120, 44, 44
_CHOICE_HEIGHT = 28
_TYPING = "My own typing speed"
_RIGHT_COLUMN = "Natterpad"  # the first panel there


class Row(NamedTuple):
    setting: str
    label: str
    hint: str
    choices: tuple[tuple[str, str], ...]  # the value, and what it is called here


_EXPLAINED = {("mind", "on"): ("page", "mind")}  # which says what is saved before it is turned on
_SWITCH = (("on", "On"), ("off", "Off"))
_PANELS = (
    ("Typing", (
        Row("language", "Language", "how words are spelled", (("english", "English"),
                                                              ("american", "English (American)"))),
        Row("display", "Show my words", "first in the pop-up, or at once", (("popup", "Pop-up"),
                                                                             ("live", "As I talk"))),
        Row("correction", "Check each phrase again", "after you let go of the key", _SWITCH),
        Row("email", "Lay out emails", "greeting and sign-off on their own lines", _SWITCH),
        Row("typing-speed", "Typing speed", "fast may lose letters in slow apps", (("normal", "Normal"),
                                                                                     ("fast", "Fast"))),
    )),
    ("Keypad", (
        Row("lights", "Lights", "of the keys and the dial", (("on", "On"), ("keys", "When used"), ("off", "Off"))),
        Row("light-level", "Brightness", "max uses more battery", (("low", "Low"), ("high", "High"), ("max", "Max"))),
        Row("talk-light", "Brighter while I talk", "may wear the keypad's memory in time", _SWITCH),
        Row("dial", "Dial moves by", "one click to the left or right", (("word", "Word"), ("letter", "Letter"))),
    )),
    ("Natterpad", (
        Row("stats", "Count my words", "numbers only, never the words", _SWITCH),
        Row("mind", "Follow my mind", "pauses and word variety, only as numbers", _SWITCH),
        Row("updates", "Look for updates", "asks GitHub once a day", _SWITCH),
        Row("gpu-sleep", "Free the GPU after", "minutes without dictation", (("1", "1"), ("5", "5"), ("30", "30"),
                                                                             ("off", "Never"))),
        Row("tray", "Toad in the top bar", "this icon", _SWITCH),
    )),
)


def draw_settings(fonts: Fonts, scale: float, problem: str) -> tuple[Image.Image, str, list[Click]]:
    """The picture, its text for screen readers, and what can be clicked, in points."""
    canvas = Canvas(WIDTH, HEIGHT, POND, fonts, scale)
    canvas.picture(_EDGE, 26, draw_shapes(toad(), canvas.px(78)))
    canvas.text(_EDGE + 96, 53, "Settings", 34, THROAT, bold=True)
    canvas.text(_EDGE + 97, 88, problem or f"Changes work at once. This is Natterpad {VERSION}.", 16,
                STRIPE if problem else QUIET)
    clicks: list[Click] = []
    left, top = _EDGE, _TOP
    for title, rows in _PANELS:
        rows = _here(rows)
        if not rows:
            continue
        if title == _RIGHT_COLUMN:
            left, top = _EDGE + _PANEL + _GAP, _TOP
        clicks += _panel(canvas, left, top, title, rows)
        top += _HEAD + len(rows) * _ROW + 8 + _GAP
    clicks += _more(canvas, left, top)
    return canvas.image, "\n".join([*([problem] if problem else []), _as_text()]), clicks


def _here(rows: tuple[Row, ...]) -> list[Row]:
    """Those that this system has, and that leave a choice."""
    rows = [row._replace(choices=tuple(choice for choice in row.choices if _allowed(row.setting, choice[0])))
            for row in rows if row.setting in SETTINGS]
    return [row for row in rows if len(row.choices) > 1]


def _allowed(setting: str, value: str) -> bool:
    try:
        SETTINGS[setting].parse(value)
    except ValueError:
        return False
    return True


def _as_text() -> str:
    lines = [f"{row.label}: {dict(row.choices).get(get(row.setting), get(row.setting))}"
             for _, rows in _PANELS for row in _here(rows)]
    title = f"Settings of Natterpad {VERSION}. They can also be changed with natterpad settings in a terminal."
    return "\n".join([title, *lines, f"{_TYPING}: {typing_speed()}"])


def _panel(canvas: Canvas, left: float, top: float, title: str, rows: list[Row]) -> list[Click]:
    canvas.box(left, top, left + _PANEL, top + _HEAD + len(rows) * _ROW + 8, REED, 12)
    canvas.text(left + _PAD, top + 24, title, 15, THROAT, bold=True)
    clicks: list[Click] = []
    for number, row in enumerate(rows):
        middle = top + _HEAD + (number + 0.5) * _ROW
        canvas.line(left + _PAD, left + _PANEL - _PAD, middle - _ROW / 2, GRASS)
        fixed = overridden(row.setting)
        canvas.text(left + _PAD, middle - 9, row.label, 14, THROAT)
        canvas.text(left + _PAD, middle + 10, _hint(row, fixed), 12, QUIET)
        clicks += _choices(canvas, left + _PANEL - _PAD, middle, row, fixed)
    return clicks


def _hint(row: Row, fixed: bool) -> str:
    if fixed:
        return "set by an environment variable"
    value = get(row.setting)  # which may have been typed in a terminal, where more is possible
    return row.hint if value in dict(row.choices) else f"now set to {value}"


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
            action = _EXPLAINED.get((row.setting, value), ("set", row.setting, value))
            clicks.append(Click((x, top, x + width, bottom), action))
        canvas.text(x + width / 2, middle, name, 13, POND if chosen else QUIET, bold=chosen, align="m")
        x += width
    return clicks


def _more(canvas: Canvas, left: float, top: float) -> list[Click]:
    canvas.box(left, top, left + _PANEL, top + 174, REED, 12)
    canvas.text(left + _PAD, top + 24, "More", 15, THROAT, bold=True)
    for number, (label, key) in enumerate((("Hold to talk", "talk-key"), ("Delete the last word", "cancel-key"))):
        middle = top + 58 + number * 28
        canvas.line(left + _PAD, left + _PANEL - _PAD, middle - 14, GRASS)
        canvas.text(left + _PAD, middle, label, 14, THROAT)
        canvas.text(left + _PANEL - _PAD, middle, get(key), 14, THROAT, bold=True, align="r")
    middle = top + 115
    canvas.line(left + _PAD, left + _PANEL - _PAD, middle - 15, GRASS)
    canvas.text(left + _PAD, middle, _TYPING, 14, THROAT)
    clicks = draw_typing_speed(canvas, left + _PANEL - _PAD, middle)
    for x, name, what in ((left + _PAD, "Edit my names", "names"), (left + _PAD + 146, "All settings", "settings")):
        area = (x, top + 136, x + 134, top + 164)
        canvas.box(*area, GRASS, 14)
        clicks.append(Click(area, ("open", what)))
        canvas.text(x + 67, top + 150, name, 13, THROAT, bold=True, align="m")
    return clicks
