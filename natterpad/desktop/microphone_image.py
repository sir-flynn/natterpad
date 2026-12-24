"""Draws the page on which the microphone for the key on the keyboard is chosen."""
from PIL import Image

from .. import consent, microphones
from ..palette import GRASS, POND, QUIET, REED, STRIPE, THROAT
from ..settings import NO_KEY, keyboard_key
from .artwork import toad
from .canvas import Canvas, Fonts
from .clicks import HEIGHT, WIDTH, Click
from .icon import draw_shapes
from .question_parts import draw_lines

_EDGE, _PAD, _TOP, _ROW = 22, 18, 134, 48
_MOST = 7  # that fit
_LONGEST = 80  # characters of a name
_SYSTEM = "The one in your computer's sound settings"
_ABOUT = ("Just plugged one in? Open this page again. A microphone in the room also hears other people there.",
          "If the one you chose is unplugged, nothing is recorded. Natterpad never takes another one instead.")


def draw_microphones(fonts: Fonts, scale: float, problem: str) -> tuple[Image.Image, str, list[Click]]:
    """The picture, its text for screen readers, and what can be clicked, in points."""
    canvas = Canvas(WIDTH, HEIGHT, POND, fonts, scale)
    canvas.picture(_EDGE, 26, draw_shapes(toad(), canvas.px(78)))
    canvas.text(_EDGE + 96, 53, "Microphone", 34, THROAT, bold=True)
    key = keyboard_key()
    about = problem or ("First choose a key beside Hold to talk on my keyboard, in the settings." if key == NO_KEY
                        else f"Which one is recorded while you hold {key}. The Vibe Key's button always uses its own.")
    canvas.text(_EDGE + 97, 88, about, canvas.fit(about, WIDTH - 2 * _EDGE - 97, 16), STRIPE if problem else QUIET)
    if key == NO_KEY:
        return canvas.image, f"Microphone. {about}", []
    chosen, there = consent.chosen(), microphones.present()
    rows = [("", _SYSTEM, not chosen)]
    if chosen and chosen.id not in (microphone.id for microphone in there):
        rows.append((chosen.id, f"{_shorten(chosen.name)} (not connected)", True))
    rows += [(one.id, _shorten(one.name), bool(chosen) and one.id == chosen.id) for one in there]
    rows.sort(key=lambda row: bool(row[0]) and not row[2])  # so that the chosen one always fits
    clicks = [click for number, row in enumerate(rows[:_MOST]) if (click := _draw_row(canvas, number, *row))]
    more = len(rows) - _MOST
    lines = [*([f"{more} more, which you can choose in your computer's sound settings."] if more > 0 else []), *_ABOUT]
    draw_lines(canvas, _TOP + _ROW * min(len(rows), _MOST) + 30, lines)
    listed = [f"{name}{', chosen' if now else ''}" for _, name, now in rows[:_MOST]]
    return canvas.image, "\n".join([f"Microphone. {about}", *listed, *lines]), clicks


def _draw_row(canvas: Canvas, number: int, id: str, name: str, now: bool) -> Click | None:
    top = _TOP + number * _ROW
    area = (_EDGE, top, WIDTH - _EDGE, top + _ROW - 6)
    middle = (area[1] + area[3]) / 2
    canvas.box(*area, REED, 12)
    canvas.box(_EDGE + _PAD, middle - 9, _EDGE + _PAD + 18, middle + 9, STRIPE if now else GRASS, 9)
    if now:
        canvas.box(_EDGE + _PAD + 5, middle - 4, _EDGE + _PAD + 13, middle + 4, POND, 4)
    canvas.text(_EDGE + _PAD + 32, middle, name, 15, THROAT, bold=now)
    return None if now else Click(area, ("microphone", id))


def _shorten(name: str) -> str:
    return name if len(name) <= _LONGEST else name[:_LONGEST - 1] + "…"
