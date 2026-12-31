"""How an AI agent suggests a writing style through `natterpad mcp`. It can't list them, as they name people, and its
answer doesn't depend on them, only on what was suggested in the last day."""
from . import style_suggestions
from .name_rules import LONGEST
from .name_tools import WAITS, Tool
from .style_rules import check_style

_NAME = {"type": "string", "maxLength": LONGEST}


def suggest_style(app: object = None, person: object = None, ending: object = "", no_full_stop: object = False) -> str:
    if not isinstance(no_full_stop, bool):
        raise ValueError("no_full_stop must be true or false")
    style = check_style(app, person, ending, not no_full_stop)
    style_suggestions.suggest(style)
    return (f"Suggested: {style}\n{WAITS} No tool shows the user's styles, so ask the user if you need to know whether "
            "it is in use. Styles need some setting up, which natterpad styles in a terminal tells the user about.")


TOOLS = {
    "suggest_style": Tool(
        "Suggest a writing style",
        "Suggest how Natterpad ends what the user dictates to one person in one app: with a few letters such as "
        "xx, without the last full stop, or both. Only if the user has said that they want this for that person. It "
        "would replace any style that they have there. Nothing changes until the user says yes in Natterpad's own "
        "window. Tell the user what the answer says.",
        {"app": {**_NAME, "description": "The app or website, such as WhatsApp"},
         "person": {**_NAME, "description": "The person's name exactly as that app shows it, such as Mum"},
         "ending": {"type": "string", "maxLength": 10, "description":
                    "What each message ends with: a few x and o, such as xx, a closing such as love, or both"},
         "no_full_stop": {"type": "boolean", "description": "true to leave out a full stop at the very end"}},
        ["app", "person"],
        {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        suggest_style),
}
