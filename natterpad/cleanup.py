"""Text fixes shared by the live words and the review: fillers and repeated words."""
import re

from .clock_times import write_times
from .folding import plain_word
from .name_matcher import spell_names
from .sayings import is_said_twice

Word = tuple[float, float, str]  # start, end, text

SENTENCE_MARKS = {".", "?", "!"}
FALSE_STOP = 0.2  # a full stop with less silence than this is Whisper splitting one sentence
_STUCK_ON = 8  # words at most, that Whisper repeats when it is stuck
_FILLER = re.compile(r"u+m+|u+h+m*|e+r+m+|er", re.IGNORECASE)
GREETINGS = frozenset(("hello", "hi", "hey", "hiya"))
# Digits are read out one at a time, and may come more often than twice.
_DIGITS = frozenset("oh zero one two three four five six seven eight nine".split())
_MEANT_TWICE = GREETINGS | _DIGITS | {"had", "bye", "very", "really"}
# These are meant when something ends after them, as in "No, no, it's fine", but not in "there's no no question".
ANSWERS = frozenset("no yes yeah yep nope okay ok right sure please sorry thanks wait stop wow exactly true".split())
_AGAIN_AND_AGAIN = re.compile(rf"\b(?!(?:{'|'.join(_DIGITS)})\b)(([^\W\d_]+)(?:\W+\2\b){{2}})(?:\W+\2\b)+",
                              re.IGNORECASE)


def split_mark(text: str) -> tuple[str, str]:
    if text.endswith("..."):
        return text[:-3], "..."
    if text and text[-1] in ".?!,":
        return text[:-1], text[-1]
    return text, ""


def capitalize(text: str) -> str:
    for index, char in enumerate(text):
        if char.isalpha():
            return text[:index] + char.upper() + text[index + 1:]
    return text


def drop_disfluencies(words: list[Word]) -> list[Word]:
    """Remove fillers and stuttered words without leaving a pause where they were."""
    kept: list[Word] = []
    pause: float | None = None  # silence before a dropped filler
    filler_end = 0.0
    capital = False
    for start, end, raw in words:
        text = raw.strip()
        body, mark = split_mark(text)
        if is_filler(body):
            filler_end = end
            if not kept:
                capital = capital or body[0].isupper()
            else:
                last_start, last_end, last = kept[-1]
                last_body, last_mark = split_mark(last)
                capital = capital or (body[0].isupper() and last_mark in SENTENCE_MARKS)
                if mark in SENTENCE_MARKS and last_mark not in SENTENCE_MARKS:
                    kept[-1] = (last_start, end, last_body + mark)
                    pause = None
                    continue
                if mark and last_mark == ",":  # the commas were only around the filler
                    kept[-1] = (last_start, last_end, last_body)
                if pause is None:
                    pause = start - last_end
            continue
        if kept and is_repeat(kept[-1][2], text, start - kept[-1][1]):
            kept[-1] = (kept[-1][0], end, split_mark(kept[-1][2])[0] + mark)
        else:
            if kept and pause is not None:
                if split_mark(kept[-1][2])[1] in SENTENCE_MARKS:
                    pause = max(pause, start - filler_end)
                kept[-1] = (kept[-1][0], start - pause, kept[-1][2])
            kept.append((start, end, capitalize(text) if capital else text))
        pause = None
        capital = False
    return kept


def count_fillers(words: list[Word]) -> int:
    return sum(is_filler(split_mark(text.strip())[0]) for _, _, text in words)


def append_words(screen: str, text: str) -> str:
    """The live text once newly heard words are added to what is already on screen."""
    words = text.split()
    shown = screen.split()
    if words and shown and is_repeat(shown[-1], words[0]):
        words = words[1:]
    if not words:
        return screen
    added = " ".join(words)
    if not shown:
        added = capitalize(added)
    separator = " " if screen and not screen.endswith(" ") else ""
    text = _AGAIN_AND_AGAIN.sub(r"\1", screen + separator + added)  # Whisper can get stuck, which the review notices
    return write_times(spell_names(text), more=True)


def drop_last_word(text: str) -> tuple[str, str]:
    """Return the text with its last word removed, and the removed piece."""
    if not text:
        return "", ""
    index = len(text)
    while index > 0 and text[index - 1].isspace():
        index -= 1
    while index > 0 and not text[index - 1].isspace():
        index -= 1
    return text[:index], text[index:]


def is_filler(body: str) -> bool:
    return not body.isupper() and _FILLER.fullmatch(body) is not None


def is_stuck(text: str) -> bool:
    """Whether the same few words come again and again, at least four times and eight words."""
    words = [split_mark(word)[0].casefold() for word in text.split()]
    for size in range(1, _STUCK_ON + 1):
        same = 0  # words in a row that are what they were that many words before
        for before, word in zip(words, words[size:]):
            same = same + 1 if word == before else 0
            if same + size >= max(4 * size, 8):
                return True
    return False


def is_repeat(previous: str, text: str, gap: float = FALSE_STOP) -> bool:
    mark = split_mark(previous)[1]
    if mark in SENTENCE_MARKS and not (mark == "." and gap < FALSE_STOP):
        return False
    bare = plain_word(text)
    if not bare or bare != plain_word(previous) or bare in ANSWERS and split_mark(text)[1]:
        return False
    spelled_letter = len(bare) == 1 and bare not in {"a", "i"}
    return not (spelled_letter or any(map(str.isdigit, bare)) or keeps_repeat(bare))


def keeps_repeat(word: str) -> bool:
    """Whether both stay wherever this word is said twice, for everybody or as the user has listed it."""
    return word in _MEANT_TWICE or is_said_twice(word)
