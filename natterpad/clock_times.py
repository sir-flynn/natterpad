"""Writes a spoken time as "18:49". The speech model writes "at 1849", "09.15" or "at eighteen hundred".

The same digits can be a year, a price, a port or a dose, so few numbers change. There must be a day right before "at",
an event such as a meeting or a train that goes with the number, or "p.m." after it. Everything else stays as it was
heard. In live typing, a time waits for the word after it, as that can be "people" or "Market Street".
"""
import re
from functools import partial

from .settings import is_on

_HOUR_WORDS = {word: str(number) for number, word in enumerate(
    ("ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty twenty-one twenty-two "
     "twenty-three").split(), 10)}

_MONTH = r"(?:january|february|march|april|may|june|july|august|september|october|november|december)"
_NTH = r"(?:\d{1,2}(?:st|nd|rd|th)?|first|second|third)"
_DATE = rf"(?:(?:{_NTH}(?: of)? {_MONTH}|{_MONTH}(?: the)? {_NTH})(?:,? \d{{4}})?)"
_WEEKDAY = r"(?:mon|tues|wednes|thurs|fri|satur|sun)day"
_PART = r"(?:morning|afternoon|evening|night)"
_DAY = (rf"(?:(?:today|tomorrow|tonight|yesterday|every day|this {_PART}|{_WEEKDAY})(?: {_PART})?"
        rf"(?:,? the {_NTH})?)")
_WHEN = rf"(?:{_DATE}|{_DAY})"
_AM_PM = r"(?: ?[ap]\.m\.| ?pm\b| ?am\b(?! (?:i|not)\b))"  # not "room 215 am I right"
_AND = r"(?:to|until|till|and|or)"

_PLAIN = rf"(?:(?:[01]\d|2[0-3])[0-5]\d|(?:{"|".join(sorted(_HOUR_WORDS, reverse=True)).replace("-", "[ -]")}) hundred)"
_TIME = rf"(?:{_PLAIN}|(?:0?[1-9]|1\d|2[0-3])\.[0-5]\d)"  # never 0.25
_HALF_DAY = r"(?:1[0-2]|0?[1-9])\.?[0-5]\d"  # 6.49, before p.m.
_YEARS = rf"(?!(?:19|20)\d\d {_AND} (?:19|20)\d\d)"

# What may come next. Any other word could be what the number counts, as in "at 1849 prices".
_NEXT = (rf"\s+(?:(?:on )?(?:the )?{_WHEN}\b(?!['’])|in the {_PART}|(?:GMT|BST|UTC)\b|(?:and|or) (?!\w+ing\b|\d)\w+|"
         r"(?:please|sharp|for|with|so|but|because|when|if|then|i|we|you|he|she|it|they|the|there|is)\b)")
_END = r"(?:\s*$|[.,?!;:)]+(?:\s*$|\s+(?!\d)))"
_ADDRESS = (r"(?!\W+(?:\w+ ){1,3}(?:street|road|avenue|lane|drive|close|way|place|square|court|crescent|terrace|"
            r"boulevard|broadway)\b)")

_EVENT = (r"(?:(?:meeting|appointment|interview|stand-?up)|(?:the|a|my|our|your|his|her|their|this|next|last|first) "
          r"(?:train|flight))(?: (?:is|was|will be|starts|started|begins|began|ends|ended|finishes|finished|leaves|"
          r"left|departs|departed|arrives|arrived|lands|landed))?")
_MEAL = r"(?:breakfast|lunch|dinner)(?: (?:is|was|will be|starts))?"
_ASK = (r"(?:remind me|wake me(?: up)?|call me|see you|let['’]s meet|meet (?:me|us|you|them)|pick (?:me|us|you) up|"
        r"be there)")
_FREE = r"(?:i['’]m|i am|we['’]re|we are) (?:free|busy|away|out|available)"

# These are at a number on some day, which is then no time.
_AMOUNT = re.compile(
    r"[£$€]|\b(?:pric(?:e|es|ed)|costs?|fares?|rates?|shares?|stocks?|index|sell|sold|buy|bought|trad(?:e|ed|ing)|"
    r"bids?|balance|budget|limit|queue|count|scores?|scored|temperature|level|port|code|pin|dose|insulin|blood sugar|"
    r"calories|weight)\b", re.IGNORECASE)
_SENTENCE_END = re.compile(r"(?<=[.?!])(?=\s)")
_LOOSE_COMMA = re.compile(rf"(\b(?:{_NTH}(?: of)? {_MONTH}|{_MONTH} {_NTH})) ,(?= \d{{4}}\b)", re.IGNORECASE)


def _rules(after: str, after_half: str) -> tuple[re.Pattern[str], ...]:
    """Each names the time it finds t, or t and u if there are two."""
    after = rf"{_ADDRESS}(?=(?: hours)?(?:{after}))"
    to_time = rf"(?P<t>{_YEARS}{_TIME}) (?:to|until|till|and) (?P<u>{_TIME}){after}"
    return tuple(re.compile(pattern, re.IGNORECASE) for pattern in (
        rf"\b{_DATE},? at (?P<t>{_TIME}){after}",  # the 11th of December 2026 at 18.49
        rf"\b{_DAY},? at (?P<t>{_PLAIN}){after}",  # tomorrow at 1849
        rf"\b(?:{_EVENT}|{_ASK}) at (?P<t>{_TIME}){after}",  # the train leaves at 09.15
        rf"\b{_MEAL} at (?P<t>{_PLAIN}){after}",  # lunch at 1230, but not at 12.50 a head
        rf"\bbe there by (?P<t>{_PLAIN}){after}",
        rf"\b{_EVENT} for (?P<t>{_TIME})(?= (?:on )?(?:the )?{_WHEN}\b(?!['’]))",  # the meeting for 1315 on Friday
        rf"\b(?:{_EVENT}|{_FREE}) (?:from|between) {to_time}",  # the meeting is from 1000 to 1130
        rf"\b(?:from|between) (?P<t>{_HALF_DAY}){_AM_PM}? (?:to|until|till|and) (?P<u>{_HALF_DAY})"
        rf"(?={_AM_PM}{after_half})",  # from 9.30 to 10.30 a.m.
        rf"\b(?:at (?P<t>{_HALF_DAY})|"  # of these, only "at" goes with 649. "Before 200 pm tablets" is no time
        rf"(?:by|from|until|till|before|after|{_WHEN},?) (?P<u>(?:1[0-2]|0?[1-9])\.[0-5]\d))"
        rf"(?={_AM_PM}(?!\s+{_AND}(?:\s*$|\s+\d)){after_half})",  # at 6.49 p.m.
    ))


_HEARD_ALL = _rules(f"{_END}|{_NEXT}", "")
_HEARD_SO_FAR = _rules(_NEXT, r"\s+\w")


def write_times(text: str, more: bool = False) -> str:
    """more: further words can still follow, so a time at the end has to wait."""
    if not is_on("times"):
        return text
    text = _LOOSE_COMMA.sub(r"\1,", text)
    return "".join(map(partial(_change, _HEARD_SO_FAR if more else _HEARD_ALL), _SENTENCE_END.split(text)))


def _change(rules: tuple[re.Pattern[str], ...], sentence: str) -> str:
    if not _AMOUNT.search(sentence):
        for rule in rules:
            sentence = rule.sub(_write, sentence)
    return sentence


def _write(found: re.Match[str]) -> str:
    text, start = found[0], found.start()
    for name in ("u", "t"):  # the last one first, so that the other stays in its place
        if found.groupdict().get(name):
            text = text[:found.start(name) - start] + _clock(found[name]) + text[found.end(name) - start:]
    return text


def _clock(heard: str) -> str:
    word = heard.lower().removesuffix(" hundred")
    if word != heard.lower():
        return f"{_HOUR_WORDS[word.replace(" ", "-")]}:00"
    digits = heard.replace(".", "")
    return f"{digits[:-2]}:{digits[-2:]}"
