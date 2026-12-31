"""Draws the question whether to change the names or writing styles, as an AI agent suggested or as the user often says
a word twice, and what the answer did."""

from PIL import Image

from .. import open_questions
from ..palette import POND, REED, STRIPE, THROAT
from ..settings import MACOS, WINDOWS
from ..style_suggestions import StyleSuggestion
from ..suggestions import Suggestion
from .artwork import toad
from .canvas import Canvas, Fonts
from .clicks import HEIGHT, WIDTH, Click
from .icon import draw_shapes
from .name_question import word_name
from .question_parts import LINE, draw_answers, draw_button, draw_lines, draw_message
from .style_question import word_style

_OFTEN = "You often say this twice in a row:"
_WHO = "An AI agent on this computer suggests:"
_FREE = "After a no, you aren't asked again. After a yes, you can still take it out under My names in the settings."
_CALM = "If you didn't ask an agent for this, choose No. Closing this window changes nothing."
_WHAT, _BUTTONS = (("names", "My names") if WINDOWS or MACOS  # where styles have no effect yet
                   else ("names and writing styles", "My names or My styles"))
_LINES, _ANSWERS, _NEXT = 362, 585, 420


def draw_suggestion(fonts: Fonts, scale: float, problem: str) -> tuple[Image.Image, str, list[Click]]:
    """The picture, its text for screen readers, and what can be clicked, in points."""
    canvas = Canvas(WIDTH, HEIGHT, POND, fonts, scale)
    waiting, done = open_questions.waiting(), open_questions.last_answer()
    if waiting and not done:
        return canvas.image, *_ask(canvas, waiting[0], len(waiting) - 1, problem)
    canvas.picture((WIDTH - 130) / 2, 70, draw_shapes(toad(), canvas.px(130)))
    if not done:
        return canvas.image, draw_message(canvas, "No question for you", (
            f"If you connect an AI agent, you can ask it to suggest {_WHAT} here.",
            f"To change them yourself, choose {_BUTTONS} in the settings.")), []
    text = draw_message(canvas, "Thank you", (done, f"You can change your {_WHAT} at any time in the settings."))
    if not waiting:
        return canvas.image, text, []
    following = draw_button(canvas, WIDTH / 2 - 70, _NEXT, f"Next ({len(waiting)})", ("suggestion", "next"))
    return canvas.image, text, [following]


def _ask(canvas: Canvas, asked: Suggestion | StyleSuggestion, more: int, problem: str) -> tuple[str, list[Click]]:
    who, calm = (_OFTEN, _FREE) if asked.is_own else (_WHO, _CALM)
    wording = word_style(asked) if isinstance(asked, StyleSuggestion) else word_name(asked)
    canvas.text(WIDTH / 2, 92, who + (f" ({more} more after this)" if more else ""), 15, THROAT, align="m")
    top = 130 if len(wording.parts) > 1 else 180
    for number, (words, text) in enumerate(wording.parts):
        _show_text(canvas, top + 112 * number, words, text)
    clicks = draw_answers(canvas, _ANSWERS, "Yes", ("suggestion", asked.id), advised=False)
    warnings, notes = [*([problem] if problem else []), *wording.warnings], [*wording.notes, calm]
    draw_lines(canvas, _LINES, warnings, STRIPE)
    draw_lines(canvas, _LINES + LINE * len(warnings), wording.effects, THROAT)
    draw_lines(canvas, _LINES + LINE * len(warnings + wording.effects), notes)
    question = " ".join(f"{words} “{text}”" for words, text in wording.parts)
    return "\n".join([who, f"{question}?", *warnings, *wording.effects, *notes]), clicks


def _show_text(canvas: Canvas, top: float, words: str, text: str) -> None:
    """The text on a panel of its own, so that it can't be taken for a part of the question."""
    canvas.text(WIDTH / 2, top, words, 17, THROAT, align="m")
    canvas.box(60, top + 20, WIDTH - 60, top + 82, REED, 12)
    canvas.text(WIDTH / 2, top + 51, text, canvas.fit(text, WIDTH - 150, 30, bold=True), THROAT, bold=True, align="m")
