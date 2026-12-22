"""Puts the greeting and the sign-off of a dictated email on lines of their own."""
import re

_GREETING = r"(?:Hi|Hello|Hey|Dear|(?:Good )?(?i:morning|afternoon|evening))"
_GROUP = r"(?:all|both|everyone|everybody|folks|team|there|sir|madam|sir or madam|sir/madam)"
_NAME = r"(?!I\b)[A-Z][\w'’-]*\.?"
_NAMES = rf"{_NAME}(?: (?:and |& )?{_NAME}){{0,3}}"
# Without a mark after it, only a group or a single name is taken for one, as the message may begin with a capital.
_MARKED = re.compile(rf"({_GREETING}(?:,? (?:(?i:{_GROUP})|{_NAMES}))?)(?<!\.)[,.!:](?: +|$)")
_UNMARKED = re.compile(rf"({_GREETING} (?:(?i:{_GROUP})|{_NAME}))(?: +(?=[A-Z]|\w+ )|$)")
_NOT_NAMES = {"Can", "Could", "Did", "Do", "How", "I'm", "I've", "I'd", "I'll", "Is", "It", "It's", "Just", "My",
              "Please", "Sorry", "Thank", "Thanks", "That", "The", "This", "We", "What", "When", "Where", "Why",
              "Would", "You"}

_CLOSING = (r"(?:(?:With )?(?:kind|best|warm|kindest|warmest|many)(?: and (?:kind|best|warm))? (?:regards|wishes)"
            r"|Regards|Yours (?:sincerely|faithfully|truly)|Sincerely|All the best|Many thanks)")
_CASUAL = r"(?:Thanks|Thank you|Thanks again|Cheers|Best|Speak soon|Talk soon|See you soon)"
_SIGNED = re.compile(rf"(?:^|(?<=[.?!,]) +)((?i:{_CLOSING}|{_CASUAL}))[,.!]? +({_NAMES})[.!]?$")
_UNSIGNED = re.compile(rf"(?:^|(?<=[.?!,]) +)((?i:{_CLOSING}))[,.!]?$")


def lay_out(text: str, at_start: bool = True) -> str:
    """The same words, with line breaks. Text without a greeting or a sign-off is returned as it was.

    at_start is False when this carries on from words that were dictated before it. A sign-off then goes below them.
    """
    space = text[len(text.rstrip()):]
    text = text.strip()
    greeting, message = _greeting(text) if at_start else ("", text)
    message, closing = _closing(message)
    if not greeting and not closing:
        return text + space
    if not at_start and not message:
        return f"\n\n{closing}{space}"
    message = message[:1].upper() + message[1:] if greeting else message
    return "\n\n".join(filter(None, (greeting, message, closing))) + (space if message or closing else "\n\n")


def _greeting(text: str) -> tuple[str, str]:
    found = _MARKED.match(text) or _UNMARKED.match(text)
    if not found or not _NOT_NAMES.isdisjoint(found[1].split()):
        return "", text
    return f"{found[1].replace(',', '')},", text[found.end():]


def _closing(text: str) -> tuple[str, str]:
    """The sign-off only counts at the very end, as "thanks, John" can be part of any sentence."""
    if found := _SIGNED.search(text):
        closing = f"{_capital(found[1])},\n{found[2].rstrip('.')}"
    elif found := _UNSIGNED.search(text):
        closing = f"{_capital(found[1])},"
    else:
        return text, ""
    message = text[:found.start()].rstrip()
    return f"{message[:-1]}." if message.endswith(",") else message, closing


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:].lower()
