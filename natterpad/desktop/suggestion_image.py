"""Draws the question whether to use what an AI agent suggested for the list of names, and what the answer did."""
import re

from PIL import Image

from .. import names, suggestions
from ..common_words import is_everyday
from ..look_closely import look_closely
from ..palette import POND, REED, STRIPE, THROAT
from ..suggestions import Suggestion
from .artwork import toad
from .canvas import Canvas, Fonts
from .clicks import HEIGHT, WIDTH, Click
from .icon import draw_shapes
from .question_parts import LINE, draw_answers, draw_button, draw_lines, draw_message

_WHO = "An AI agent on this computer suggests:"
_CALM = "If you didn't ask an agent for this, choose No. Closing this window changes nothing."
_LINES, _ANSWERS, _NEXT = 362, 585, 420
_LONGEST = 80  # characters of a list that fit


def draw_suggestion(fonts: Fonts, scale: float, problem: str) -> tuple[Image.Image, str, list[Click]]:
    """The picture, its text for screen readers, and what can be clicked, in points."""
    canvas = Canvas(WIDTH, HEIGHT, POND, fonts, scale)
    waiting, done = suggestions.waiting(), suggestions.last_answer()
    if waiting and not done:
        return canvas.image, *_ask(canvas, waiting[0], len(waiting) - 1, problem)
    canvas.picture((WIDTH - 130) / 2, 70, draw_shapes(toad(), canvas.px(130)))
    if not done:
        return canvas.image, draw_message(canvas, "No name to check", (
            "If you connect an AI agent, you can ask it to suggest names here.",
            "To change them yourself, choose Edit my names in the settings.")), []
    text = draw_message(canvas, "Thank you", (done, "You can change your names at any time in the settings."))
    if not waiting:
        return canvas.image, text, []
    following = draw_button(canvas, WIDTH / 2 - 70, _NEXT, f"Next ({len(waiting)})", ("suggestion", "next"))
    return canvas.image, text, [following]


def _ask(canvas: Canvas, asked: Suggestion, more: int, problem: str) -> tuple[str, list[Click]]:
    name, heard = _plain(asked.name), _plain(asked.heard)
    if asked.forget:
        parts, end = (("Stop correcting", name),), "It is then typed as the speech model writes it."
    elif heard:
        parts, end = (("When you say", heard), ("type", name)), ""
    else:
        parts, end = (("Always write this name as", name),), "Also in the middle of a sentence or a command."
    canvas.text(WIDTH / 2, 92, _WHO + (f" ({more} more after this)" if more else ""), 15, THROAT, align="m")
    top = 130 if len(parts) > 1 else 180
    for number, (words, text) in enumerate(parts):
        _show_text(canvas, top + 112 * number, words, text)
    clicks = draw_answers(canvas, _ANSWERS, "Yes", ("suggestion", asked.id), advised=False)
    warnings = [*([problem] if problem else []), *_warnings(name, heard, asked.forget)]
    draw_lines(canvas, _LINES, warnings, STRIPE)
    lines = [line for line in (end, *_effects(asked), _CALM) if line]
    draw_lines(canvas, _LINES + LINE * len(warnings), lines)
    question = " ".join(f"{words} “{text}”" for words, text in parts)
    return "\n".join([_WHO, f"{question}?", *warnings, *lines]), clicks


def _show_text(canvas: Canvas, top: float, words: str, text: str) -> None:
    """The text on a panel of its own, so that it can't be taken for a part of the question."""
    canvas.text(WIDTH / 2, top, words, 17, THROAT, align="m")
    canvas.box(60, top + 20, WIDTH - 60, top + 82, REED, 12)
    canvas.text(WIDTH / 2, top + 51, text, canvas.fit(text, WIDTH - 150, 30, bold=True), THROAT, bold=True, align="m")


def _warnings(name: str, heard: str, forget: bool) -> list[str]:
    if forget:
        return []
    everyday = [word for word in re.split("[ .-]", heard or name) if is_everyday(word)]
    are = "is an everyday word" if len(everyday) == 1 else "are everyday words"
    words = " and ".join(f"“{word}”" for word in everyday)
    warnings = [f"Take care: {words} {are}, so ordinary sentences change too."] if everyday else []
    return [*warnings, *look_closely(heard), *look_closely(name)]


def _effects(asked: Suggestion) -> list[str]:
    before = names.find(names.load(), asked.name)
    if asked.forget:
        also = ", ".join(before.heard) if before else ""
        return [_plain(f"Also forgotten: {also}"[:_LONGEST] + ("…" if len(also) > _LONGEST else ""))] if also else []
    effects = []
    if asked.heard:
        effects.append(f"Everywhere, in commands too: “the {asked.heard} screen” becomes “the {asked.name} screen”.")
    if before and before.name != asked.name:
        effects.append(f"Until now, this name was written as {_plain(before.name)[:_LONGEST]}.")
    return effects


def _plain(text: str) -> str:
    """Without anything that can't be seen, or that turns the text around."""
    return "".join(char if char.isprintable() else "\ufffd" for char in text)
