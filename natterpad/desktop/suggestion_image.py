"""Draws the question whether to change the list of names, as an AI agent suggested or as the user often says a word
twice, and what the answer did."""

from PIL import Image

from .. import names, suggestions
from ..look_closely import describe_letters, differences, is_address
from ..name_rules import everyday_words
from ..palette import POND, REED, STRIPE, THROAT
from ..sayings import is_twice
from ..spelling import every_spelling
from ..suggestions import Suggestion
from .artwork import toad
from .canvas import Canvas, Fonts
from .clicks import HEIGHT, WIDTH, Click
from .icon import draw_shapes
from .question_parts import LINE, draw_answers, draw_button, draw_lines, draw_message

_OFTEN = "You often say this twice in a row:"
_WHO = "An AI agent on this computer suggests:"
_FREE = "After a no, you aren't asked again. After a yes, you can still take it out under My names in the settings."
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
        return canvas.image, draw_message(canvas, "No question for you", (
            "If you connect an AI agent, you can ask it to suggest names here.",
            "To change them yourself, choose My names in the settings.")), []
    text = draw_message(canvas, "Thank you", (done, "You can change your names at any time in the settings."))
    if not waiting:
        return canvas.image, text, []
    following = draw_button(canvas, WIDTH / 2 - 70, _NEXT, f"Next ({len(waiting)})", ("suggestion", "next"))
    return canvas.image, text, [following]


def _ask(canvas: Canvas, asked: Suggestion, more: int, problem: str) -> tuple[str, list[Click]]:
    name, heard = _plain(asked.name), _plain(asked.heard)
    own = asked.is_own
    who, calm = (_OFTEN, _FREE) if own else (_WHO, _CALM)
    if own:
        parts, end = (("Keep both words, and type", name),), _when_typed(name)
    elif asked.forget:
        what = "No longer keep both words of" if is_twice(name) else "Stop correcting"
        parts, end = ((what, name),), "It is then typed as the speech model writes it."
    elif heard:
        parts, end = (("When Natterpad hears", heard), ("type", name)), "Everywhere, also in commands."
    else:
        parts, end = (("Always write this name as", name),), "Everywhere, also in commands."
    canvas.text(WIDTH / 2, 92, who + (f" ({more} more after this)" if more else ""), 15, THROAT, align="m")
    top = 130 if len(parts) > 1 else 180
    for number, (words, text) in enumerate(parts):
        _show_text(canvas, top + 112 * number, words, text)
    clicks = draw_answers(canvas, _ANSWERS, "Yes", ("suggestion", asked.id), advised=False)
    warnings = [*([problem] if problem else []), *([] if own else _warnings(name, heard, asked.forget))]
    draw_lines(canvas, _LINES, warnings, STRIPE)
    difference = [differences(heard, name)] if heard else []
    draw_lines(canvas, _LINES + LINE * len(warnings), difference, THROAT)
    lines = [end, *([] if own else _effects(asked)), calm]
    draw_lines(canvas, _LINES + LINE * len(warnings + difference), lines)
    question = " ".join(f"{words} “{text}”" for words, text in parts)
    return "\n".join([who, f"{question}?", *warnings, *difference, *lines]), clicks


def _when_typed(saying: str) -> str:
    if saying[-1].isalnum():
        return "Without a yes, the second one is taken for a stutter and left out."
    return f"Where it stands alone. Without a yes, it is typed as “{saying[:-1].replace(' ', ', ')}”."


def _show_text(canvas: Canvas, top: float, words: str, text: str) -> None:
    """The text on a panel of its own, so that it can't be taken for a part of the question."""
    canvas.text(WIDTH / 2, top, words, 17, THROAT, align="m")
    canvas.box(60, top + 20, WIDTH - 60, top + 82, REED, 12)
    canvas.text(WIDTH / 2, top + 51, text, canvas.fit(text, WIDTH - 150, 30, bold=True), THROAT, bold=True, align="m")


def _warnings(name: str, heard: str, forget: bool) -> list[str]:
    if forget:
        return []
    warnings = []
    if everyday := everyday_words(name, heard):
        words = " and ".join(filter(None, (", ".join(f"“{word}”" for word in everyday[:-1]), f"“{everyday[-1]}”")))
        warnings.append(f"Take care: {words} {'is an everyday word' if len(everyday) == 1 else 'are everyday words'}, "
                        "so ordinary sentences change too.")
    if is_address(name) or is_address(heard):
        warnings.append("Take care: this changes a web address.")
    return warnings


def _effects(asked: Suggestion) -> list[str]:
    before = names.find(names.load(), asked.name)
    if asked.forget:
        also = ", ".join(before.heard) if before else ""
        return [_plain(f"Also forgotten: {also}"[:_LONGEST] + ("…" if len(also) > _LONGEST else ""))] if also else []
    effects = []
    if others := every_spelling(asked.heard)[1:]:
        effects.append(f"Its other spelling changes too: {', '.join(f'“{other}”' for other in others)}.")
    if before and before.name != asked.name:
        effects.append(f"Until now, this name was written as {_plain(before.name)[:_LONGEST]}.")
    return [*effects, describe_letters(asked.name)]


def _plain(text: str) -> str:
    """Without anything that can't be seen, or that turns the text around."""
    return "".join(char if char.isprintable() else "\ufffd" for char in text)
