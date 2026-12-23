"""Draws the question whether to use another microphone, for somebody without a Vibe Key, and what follows it."""
from PIL import Image

from .. import consent
from ..palette import POND, THROAT
from ..settings import NO_KEY, keyboard_key
from .artwork import toad
from .canvas import Canvas, Fonts
from .clicks import HEIGHT, WIDTH, Click
from .icon import draw_shapes
from .question_parts import draw_answers, draw_lines, draw_message

_ABOUT = (
    "Natterpad records only while you hold your talk key. The Vibe Key's button only ever records the Vibe Key.",
    "Another microphone is used only if you turn that on.", "",
    "A microphone in the room also hears other people who are talking there.",
    "You can turn this off again in the settings, and then only a Vibe Key is recorded.",
    "If you have a Vibe Key, choose No and plug in its dongle.")
_LONGEST = 44  # characters of the microphone's name that fit in the question
_BUTTONS = 330


def draw_question(fonts: Fonts, scale: float, problem: str) -> tuple[Image.Image, str, list[Click]]:
    """The picture, its text for screen readers, and what can be clicked, in points."""
    canvas = Canvas(WIDTH, HEIGHT, POND, fonts, scale)
    canvas.picture((WIDTH - 130) / 2, 70, draw_shapes(toad(), canvas.px(130)))
    microphone, key = consent.offered(), consent.suggested_key()
    if (chosen := keyboard_key()) != NO_KEY:
        text = draw_message(canvas, f"Hold {chosen} to talk", (
            "Let go, and your words are typed where you were working.",
            "If your desktop asks whether Natterpad may use this key, say yes there too.",
            "", "You can choose another key, or turn this off, in the settings."))
        return canvas.image, text, []
    if not microphone or not key:
        text = draw_message(canvas, "Only a Vibe Key is recorded", (
            "To use another microphone after all, choose a key for it in the settings.",))
        return canvas.image, text, []
    question = f"Use {_shorten(microphone.name)} while you hold {key}?"
    canvas.text(WIDTH / 2, 236, "No Vibe Key found.", 30, THROAT, bold=True, align="m")
    canvas.text(WIDTH / 2, 286, question, 19, THROAT, align="m")
    clicks = draw_answers(canvas, _BUTTONS, "Yes, use it", ("answer",))
    lines = [*([problem, ""] if problem else []), *_ABOUT]
    draw_lines(canvas, 414, lines)
    return canvas.image, "\n".join([f"No Vibe Key found. {question}", *filter(None, lines)]), clicks


def _shorten(name: str) -> str:
    return name if len(name) <= _LONGEST else name[:_LONGEST - 1] + "…"
