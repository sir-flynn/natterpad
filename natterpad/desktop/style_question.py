"""What the question says about a writing style that an AI agent suggests."""
from ..style_suggestions import StyleSuggestion
from ..styles import find
from ..writing_style import Style, styled
from .question_parts import Wording

_EXAMPLE = "See you at six."


def word_style(asked: StyleSuggestion) -> Wording:
    """The two texts are those of a line in styles.txt. No name or ending can hold the comma or the = between them."""
    where = f"{asked.app}, {asked.person}"
    return Wording(
        (("When you write in this app to this person", where), ("end your messages like this", _how(asked.style))), [],
        [f"“{_EXAMPLE}” is then typed as “{styled(_EXAMPLE, asked.style)}”.", *_replaced(asked)],
        ["Only in the pop-up, for what you say with the Vibe Key, and only in chats with exactly this name.",
         "Run natterpad styles in a terminal to see if anything is missing."])


def _replaced(asked: StyleSuggestion) -> list[str]:
    before, everybody = find(asked.app, asked.person), find(asked.app)
    if before and before[2:] == asked.style[2:]:
        return ["You have this style already, so a yes changes nothing."]
    if before:
        return [f"It replaces the style that you have for this person: {_how(before)}."]
    if everybody:
        return [f"For this person, it is used instead of your style for the whole app: {_how(everybody)}."]
    return []


def _how(style: Style) -> str:
    return str(style).rpartition(" = ")[2]
