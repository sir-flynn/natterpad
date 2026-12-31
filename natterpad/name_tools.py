"""What an AI agent can do with the list of names through `natterpad mcp`."""
from collections.abc import Callable
from typing import NamedTuple

from . import names, suggestions
from .name_rules import LONGEST, check_heard, check_name, check_room
from .sayings import is_twice
from .spelling import every_spelling

_NAME = {"type": "string", "maxLength": LONGEST}
WAITS = ("This is only a suggestion, and it is not in use. The user has to say yes in Natterpad's own window, and you "
         "can't do that for them. Tell them to click Natterpad's toad and choose Answer a question, or to open its "
         "settings. It expires after a day.")
_LISTED = f"{WAITS} list_names shows when it is in use."


class Tool(NamedTuple):
    title: str
    description: str
    properties: dict
    required: list[str]
    annotations: dict
    run: Callable[..., str]


def list_names() -> str:
    entries = names.read()
    text = "The list is empty." if not entries else (
        "In use now, one name per line. After = is what it is also heard as. A word that is there twice is kept when "
        "the user says it twice.\n" + "\n".join(map(str, entries)))
    count = len(suggestions.waiting())
    return f"{text}\nNot in use: {count} waiting for the user's answer." if count else text


def teach_name(name: object = None, heard_as: object = None) -> str:
    entries = names.read()
    if not isinstance(name, str) or name not in {entry.name for entry in entries} or len(name) > LONGEST:
        name = check_name(name)  # the user has already chosen the others
    heard = "" if heard_as is None else check_heard(heard_as)
    if heard and is_twice(name):
        raise ValueError("this is something that the user says twice, and not a name")
    before, after = names.plan(name, [heard] if heard else [])
    names.plan(name, every_spelling(heard) if heard else [])  # raises if one of them already stands for another name
    if before == after:
        return "Nothing to suggest: the list already has this."
    check_room(entries, new_name=before is None)
    suggestions.suggest(name, heard)
    return f"Suggested: {f'{name} = {heard}' if heard else name}\n{_LISTED}"


def forget_name(name: object = None) -> str:
    known = names.find(names.read(), name) if isinstance(name, str) else None
    if not known or len(known.name) > LONGEST:
        raise ValueError(f"no name of at most {LONGEST} characters in the list is like this")
    suggestions.suggest(known.name, forget=True)
    return f"Suggested: to remove the name.\n{_LISTED}"


TOOLS = {
    "list_names": Tool(
        "List names", "List the names that Natterpad always spells one way, and what each is also heard as.",
        {}, [], {"readOnlyHint": True, "openWorldHint": False}, list_names),
    "teach_name": Tool(
        "Suggest a name", "Suggest that Natterpad always spells a name this way when the user says it, and optionally in "
        "place of what it wrote by mistake. Nothing changes until the user says yes in Natterpad's own window. If the "
        "name is there already, heard_as is added to it. Tell the user what the answer says.",
        {"name": {**_NAME, "description": "The name, spelled exactly as it should be typed, such as scOS"},
         "heard_as": {**_NAME, "description":
                      "What was written instead, such as \"es cos\". Only a mistake that the user has really seen. It is "
                      "then changed everywhere, so everyday words are refused"}},
        ["name"], {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        teach_name),
    "forget_name": Tool(
        "Suggest to forget a name", "Suggest to remove a name and all that it is heard as from the list. Nothing changes "
        "until the user says yes in Natterpad's own window. Tell the user what the answer says.",
        {"name": {"type": "string", "description": "A name that is in the list"}},
        ["name"], {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        forget_name),
}
