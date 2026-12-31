"""What an AI agent may suggest as a writing style. A web page it reads could steer it, and an ending goes to somebody
else in the user's name. So it is stricter than styles.txt: only kisses and a few closings, as no list of the words that
could turn a message around would ever be complete.
"""
import re

from .name_rules import check_characters
from .styles import parse
from .writing_style import Style

_CLOSING = "love|love you|hugs|kisses|thanks|thank you|bye|goodbye|goodnight"
_ENDING = re.compile(rf"(?:(?:{_CLOSING})(?: |$))?(?:[xo ]*x[xo ]*)?", re.IGNORECASE)


def check_style(app: object, person: object, ending: object, full_stop: object) -> Style:
    """Raises ValueError with advice for the agent. It never depends on the styles that the user has."""
    if not isinstance(ending, str) or not isinstance(full_stop, bool):
        raise ValueError("ending must be a text, and no_full_stop true or false")
    style = Style(check_characters(app, "app"), check_characters(person, "person"), ending.strip(" "), full_stop)
    if not style.ending and full_stop:
        raise ValueError("say what to change: an ending, no_full_stop, or both")
    if parse(str(style)) != style:
        raise ValueError("an ending has single spaces, and only the ending itself")
    if not _ENDING.fullmatch(style.ending):
        raise ValueError("an ending is a few x and o, or a closing such as love or thanks, with or without them. "
                         "Other words and numbers could change what a message says. The user can still write them "
                         "under My styles in Natterpad's settings")
    return style
