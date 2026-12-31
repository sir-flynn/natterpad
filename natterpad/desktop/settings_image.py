"""Draws the settings page of Natterpad's window, and says what a click on each part of it does."""
from typing import NamedTuple

from PIL import Image

from .. import consent, open_questions
from ..connected import is_connected
from ..palette import GRASS, POND, QUIET, REED, STRIPE, THROAT
from ..settings import MACOS, NO_KEY, SETTINGS, WINDOWS, get, overridden
from ..version import VERSION
from .artwork import toad
from .canvas import Canvas, Fonts
from .clicks import HEIGHT, WIDTH, Click
from .icon import draw_shapes
from .pills import Pill, draw_pills
from .typing_speed import draw_typing_speed, typing_speed

_EDGE, _GAP, _PAD = 22, 14, 18
_MORE = 230  # the height of the last panel
_PANEL = (WIDTH - 2 * _EDGE - _GAP) / 2
_TOP, _HEAD, _ROW = 120, 44, 39.5
_TYPING = "My own typing speed"
_KEYPAD, _RIGHT_COLUMN = "Keypad", "Natterpad"  # the second is the first panel there
_NO_KEYPAD = "no keypad connected"
_LONGEST = 34  # characters of a microphone's name that fit beside its label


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
        Row("learn", "Ask about my repeats", "if you often say a word twice", _SWITCH),
        Row("email", "Lay out emails", "greeting and sign-off on their own lines", _SWITCH),
        Row("typing-speed", "Typing speed", "fast may lose letters in slow apps", (("normal", "Normal"),
                                                                                     ("fast", "Fast"))),
    )),
    (_KEYPAD, (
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
_MICROPHONE = "Its microphone"
_KEYBOARD = Row("keyboard-key", "Hold to talk on my keyboard", "to use another microphone",
                ((NO_KEY, "Off"), ("F8", "F8"), ("F9", "F9"), ("F10", "F10")))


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
    keypad = is_connected()
    left, top = _EDGE, _TOP
    for title, rows in _PANELS:
        rows = _here(rows)
        if not rows:
            continue
        if title == _RIGHT_COLUMN:
            left, top = _EDGE + _PANEL + _GAP, _TOP
        clicks += _panel(canvas, left, top, title, rows, _NO_KEYPAD if title == _KEYPAD and not keypad else "")
        top += _HEAD + len(rows) * _ROW + 8 + _GAP
    clicks += _more(canvas, left, top, typed, keypad)
    return canvas.image, "\n".join([*([problem] if problem else []), _as_text(keypad)]), clicks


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


def _as_text(keypad: bool) -> str:
    lines = [f"{row.label}: {dict(row.choices).get(get(row.setting), get(row.setting))}"
             for _, rows in _PANELS for row in _here(rows)]
    title = f"Settings of Natterpad {VERSION}. They can also be changed with natterpad settings in a terminal."
    keyboard, count = get(_KEYBOARD.setting), len(open_questions.waiting())
    return "\n".join([title, *([] if keypad else [_NO_KEYPAD.capitalize()]), *lines,
                      f"{_KEYBOARD.label}: {dict(_KEYBOARD.choices).get(keyboard, keyboard)}, {_keyboard_hint(False)}",
                      f"{_MICROPHONE}: {_microphone()}",
                      f"{_TYPING}: {typing_speed()}",
                      *([f"Answer a question: {count} waiting"] if count else [])])


def _panel(canvas: Canvas, left: float, top: float, title: str, rows: list[Row], beside: str) -> list[Click]:
    canvas.box(left, top, left + _PANEL, top + _HEAD + len(rows) * _ROW + 8, REED, 12)
    canvas.text(left + _PAD, top + 24, title, 15, THROAT, bold=True)
    if beside:
        canvas.text(left + _PANEL - _PAD, top + 24, beside, 12, STRIPE, align="r")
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


def _keyboard_hint(fixed: bool) -> str:
    key, asked = get(_KEYBOARD.setting), consent.shortcut()
    if fixed or key == NO_KEY:
        return _hint(_KEYBOARD, fixed)
    if asked and asked[1] and asked[0] == key != asked[1]:  # another one was picked in the desktop's own window
        return f"your desktop uses {asked[1]}"[:_LONGEST + 10]
    return "hold it while you talk" if key in dict(_KEYBOARD.choices) else f"now set to {key}"


def _microphone() -> str:
    if get(_KEYBOARD.setting) == NO_KEY:
        return "choose a key first"
    if not (microphone := consent.chosen()):
        return "as in your sound settings"
    name = microphone.name
    return name if len(name) <= _LONGEST else name[:_LONGEST - 1] + "…"


def _more(canvas: Canvas, left: float, top: float, typed: str | None, keypad: bool) -> list[Click]:
    """The keys, and what else is changed in a way of its own."""
    right = left + _PANEL - _PAD
    canvas.box(left, top, left + _PANEL, top + _MORE, REED, 12)
    canvas.text(left + _PAD, top + 24, "More", 15, THROAT, bold=True)
    for number, (label, key, keypad_only) in enumerate((
            ("Hold to talk on the keypad", "talk-key", True),
            ("Delete the last word", "cancel-key", not (WINDOWS or MACOS)))):  # those can't tell keyboards apart
        middle = top + 54 + number * 26
        canvas.line(left + _PAD, right, middle - 13, GRASS)
        canvas.text(left + _PAD, middle, label, 14, THROAT)
        missing = keypad_only and not keypad
        canvas.text(right, middle, f"{_NO_KEYPAD}, {get(key)}" if missing else get(key), 12 if missing else 14,
                    STRIPE if missing else THROAT, bold=not missing, align="r")
    middle, fixed = top + 114, overridden(_KEYBOARD.setting)
    canvas.line(left + _PAD, right, middle - 21, GRASS)
    canvas.text(left + _PAD, middle - 9, _KEYBOARD.label, 14, THROAT)
    canvas.text(left + _PAD, middle + 10, _keyboard_hint(fixed), 12, QUIET)
    free = tuple(choice for choice in _KEYBOARD.choices if choice[0] not in (get("talk-key"), get("cancel-key")))
    clicks = _choices(canvas, right, middle, _KEYBOARD._replace(choices=free), fixed)
    middle, off = top + 149, get(_KEYBOARD.setting) == NO_KEY
    canvas.line(left + _PAD, right, middle - 14, GRASS)
    canvas.text(left + _PAD, middle, _MICROPHONE, 14, THROAT)
    canvas.text(right, middle, _microphone() if off else f"{_microphone()}  ›", 13, QUIET if off else STRIPE,
                bold=not off, align="r")
    if not off:
        clicks.append(Click((left + _PAD, middle - 13, right, middle + 13), ("page", "microphones")))
    middle = top + 178
    canvas.line(left + _PAD, right, middle - 15, GRASS)
    canvas.text(left + _PAD, middle, _TYPING, 14, THROAT)
    clicks += draw_typing_speed(canvas, right, middle, typed)
    files = ("names",) if WINDOWS or MACOS else ("names", "styles")  # styles have no effect there yet
    for number, what in enumerate(files):
        file = (left + _PAD + number * 98, top + 194, left + _PAD + number * 98 + 92, top + 222)
        canvas.box(*file, GRASS, 14)
        canvas.text((file[0] + file[2]) / 2, top + 208, f"My {what}", 13, THROAT, bold=True, align="m")
        clicks.append(Click(file, ("open", what)))
    advanced = (right - 70, top + 194, right, top + 222)  # opens a terminal, for all of the settings
    canvas.text(right, top + 208, "Advanced", 13, QUIET, align="r")
    if count := len(open_questions.waiting()):
        check = ((left + _PAD + 98, top + 194, left + _PAD + 276, top + 222) if len(files) == 1
                 else (right - 178, top + 7, right, top + 35))
        canvas.box(*check, STRIPE, 14)
        canvas.text((check[0] + check[2]) / 2, (check[1] + check[3]) / 2, f"Answer a question ({count})", 13, POND,
                    bold=True, align="m")
        clicks.append(Click(check, ("page", "names")))
    return [*clicks, Click(advanced, ("open", "settings"))]
