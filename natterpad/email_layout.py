"""Puts the greeting and the sign-off of a dictated email on lines of their own.

Anything doubtful stays as it was said, as a wrong line break is worse than a missing one.
"""
import re

_TITLE = r"(?:Dr|Mr|Mrs|Ms|Prof)"
_NAME = rf"(?!I\b)(?:{_TITLE}\.? )?[A-Z][\w'’-]*"
_NAMES = rf"{_NAME}(?: (?:and |& )?{_NAME}){{0,3}}"
_GROUP = r"(?i:all|both|everyone|everybody|folks|team|there|sir or madam|sir/madam|sir|madam)"
_HELLO = r"(?:(?P<hello>Hi|Hello|Hey)(?:,? (?i:(?P=hello)))?|Dear|(?:Good )?(?i:morning|afternoon|evening))"
_GREETING = re.compile(rf"({_HELLO}(?P<who>,? (?:{_GROUP}|{_NAMES}))?)"
                       r"(?:[,.!:](?: +|$)|$)")
_AGAIN = re.compile(r"(?:Hi|Hello|Hey)\b", re.IGNORECASE)  # "Hello, hello again"
_ONLY_TITLE = re.compile(rf" {_TITLE}$")  # its full stop doesn't end the greeting
_CLOSING = (r"(?i:(?:with )?(?:kind|best|warm|kindest|warmest)(?: and (?:kind|best|warm))? (?:regards|wishes)|regards"
            r"|yours (?:sincerely|faithfully|truly)|sincerely|all the best|many thanks)")
_CASUAL = r"(?i:thanks|thank you|thanks again|cheers|best|speak soon|talk soon|see you soon)"
_START = r"(?:^|(?<=[.?!,]) +)"
_SIGNED = re.compile(rf"{_START}(?:({_CLOSING})[,.!]? |({_CASUAL}), )({_NAMES})[.!]?$")
_UNSIGNED = re.compile(rf"{_START}({_CLOSING})[,.!]?$")


def lay_out(text: str, at_start: bool = True, follows: bool = False) -> str:
    """The same words, with line breaks. Text without a greeting or a sign-off is returned as it was.

    at_start is False when words are known to come before it, so that it can't be a greeting.
    follows is True when it probably carries on from words dictated before it. A sign-off then goes below them.
    """
    words = text.strip()
    greeting, message = _greeting(words) if at_start else ("", words)
    message, closing = _closing(message, greeting, follows)
    if not greeting and not closing:
        return text
    if greeting and message.split(maxsplit=1)[:1] and message.split(maxsplit=1)[0].islower():  # not scOS or iPhone
        message = message[0].upper() + message[1:]
    laid_out = "\n\n".join(filter(None, (greeting, message, closing)))
    if not closing and not message:
        return laid_out + "\n\n"
    above = "\n\n" if follows and not greeting and not message else ""
    return above + laid_out + text[len(text.rstrip()):]


def _greeting(text: str) -> tuple[str, str]:
    if not (found := _GREETING.match(text)) or _ONLY_TITLE.search(found[1]):
        return "", text
    if found["hello"] and not found["who"] and _AGAIN.match(text, found.end()):
        return "", text
    return f"{found[1].replace(',', '')},", text[found.end():]


def _closing(text: str, greeting: str, follows: bool) -> tuple[str, str]:
    """The sign-off only counts at the very end.

    "Thanks, John" may also be said to John, so it needs a greeting to somebody else, or to stand alone.
    """
    if found := _SIGNED.search(text):
        name = found[3]
        greeted = not set(name.split()).isdisjoint(re.findall(r"[^\s,]+", greeting))
        if greeted or (found[2] and not greeting and (found.start() or not follows)):
            return text, ""
        closing = f"{_capital(found[1] or found[2])},\n{name}"
    elif (found := _UNSIGNED.search(text)) and (found.start() or follows):  # alone, it may be the whole message
        closing = f"{_capital(found[1])},"
    else:
        return text, ""
    message = text[:found.start()].rstrip()
    return f"{message[:-1]}." if message.endswith(",") else message, closing


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:].lower()
