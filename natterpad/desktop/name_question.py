"""What the question says about a change to the list of names."""
from .. import names
from ..look_closely import describe_letters, differences, is_address
from ..name_rules import everyday_words
from ..sayings import is_twice
from ..spelling import every_spelling
from ..suggestions import Suggestion
from .question_parts import Wording

_LONGEST = 80  # characters of a list that fit


def word_name(asked: Suggestion) -> Wording:
    name, heard = _plain(asked.name), _plain(asked.heard)
    if asked.is_own:
        return Wording((("Keep both words, and type", name),), [], [], [_when_typed(name)])
    if asked.forget:
        what = "No longer keep both words of" if is_twice(name) else "Stop correcting"
        parts, end = ((what, name),), "It is then typed as the speech model writes it."
    elif heard:
        parts, end = (("When Natterpad hears", heard), ("type", name)), "Everywhere, also in commands."
    else:
        parts, end = (("Always write this name as", name),), "Everywhere, also in commands."
    return Wording(parts, _warnings(name, heard, asked.forget), [differences(heard, name)] if heard else [],
                   [end, *_effects(asked)])


def _when_typed(saying: str) -> str:
    if saying[-1].isalnum():
        return "Without a yes, the second one is taken for a stutter and left out."
    return f"Where it stands alone. Without a yes, it is typed as “{saying[:-1].replace(' ', ', ')}”."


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
        return [_shorten(_plain(f"Also forgotten: {also}"))] if also else []
    effects = []
    if others := every_spelling(asked.heard)[1:]:
        effects.append(f"Its other spelling changes too: {', '.join(f'“{other}”' for other in others)}.")
    if before and before.name != asked.name:
        effects.append(f"Until now, this name was written as {_shorten(_plain(before.name))}.")
    return [*effects, describe_letters(asked.name)]


def _shorten(text: str) -> str:
    return text if len(text) <= _LONGEST else text[:_LONGEST] + "…"


def _plain(text: str) -> str:
    """Without anything that can't be seen, or that turns the text around."""
    return "".join(char if char.isprintable() else "\ufffd" for char in text)
