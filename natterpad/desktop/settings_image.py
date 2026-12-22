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
from .pills import Pill, draw_pills
from .typing_speed import draw_typing_speed, typing_speed

_EDGE, _GAP, _PAD = 22, 14, 18
_PANEL = (WIDTH - 2 * _EDGE - _GAP) / 2
_TOP, _HEAD, _ROW = 120, 44, 44
_TYPING = "My own typing speed"
_RIGHT_COLUMN = "Natterpad"  # the first panel there
ADVANCED = (WIDTH - _EDGE - 134, HEIGHT - 48, WIDTH - _EDGE, HEIGHT - 20)  # opens a terminal, for all of them


class Row(NamedTuple):
    setting: str
    label: str
    hint: str
    choices: tuple[tuple[str, str], ...]  # the value, and what it is called here


_EXPLAINED = {("mind", "on"): ("page", "mind")}  # which says what is saved before it is turned on
_SWITCH = (("on", "On"), ("off", "Off"))
_PANELS = (
    ("Typing", (
        Row("language", "Dictionary", "British or American spelling", (("english", "English"),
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
        Row("mind", "Follow my mind", "hesitation and word variety, as numbers", _SWITCH),
        Row("updates", "Look for updates", "asks GitHub once a day", _SWITCH),
        Row("gpu-sleep", "Free the GPU after", "minutes without dictation", (("1", "1"), ("5", "5"), ("30", "30"),
                                                                             ("off", "Never"))),
        Row("tray", "Toad in the top bar", "this icon", _SWITCH),
    )),
)


def draw_settings(fonts: Fonts, scale: float, problem: str, typed: str | None) -> tuple[Image.Image, str, list[Click]]:
    """The picture, its text for screen readers, and what can be clicked, in points.

    typed is what has been typed of the typing speed, while that is being changed.
    """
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
    clicks += _more(canvas, left, top, typed)
    canvas.text(ADVANCED[2] - 4, (ADVANCED[1] + ADVANCED[3]) / 2, "Advanced settings", 13, QUIET, align="r")
    clicks.append(Click(ADVANCED, ("open", "settings")))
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
    now = get(row.setting)
    return draw_pills(canvas, right, middle, [
        Pill(name, value == now, None if value == now else
             _EXPLAINED.get((row.setting, value), ("set", row.setting, value)))
        for value, name in row.choices], POND, fixed)


def _more(canvas: Canvas, left: float, top: float, typed: str | None) -> list[Click]:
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
    clicks = draw_typing_speed(canvas, left + _PANEL - _PAD, middle, typed)
    names = (left + _PAD, top + 136, left + _PAD + 134, top + 164)
    canvas.box(*names, GRASS, 14)
    canvas.text((names[0] + names[2]) / 2, top + 150, "Edit my names", 13, THROAT, bold=True, align="m")
    return [*clicks, Click(names, ("open", "names"))]
