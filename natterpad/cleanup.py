"""Text fixes shared by the live words and the review: names, fillers, and repeated words."""
import re
from functools import lru_cache

from .names import Name, load

Word = tuple[float, float, str]  # start, end, text

SENTENCE_MARKS = {".", "?", "!"}
FALSE_STOP = 0.2  # a full stop with less silence than this is Whisper splitting one sentence
_STUCK_ON = 8  # words at most, that Whisper repeats when it is stuck
_FILLER = re.compile(r"u+m+|u+h+m*|e+r+m+|er", re.IGNORECASE)
# Doubles that are usually meant: "had had", and digits read out one at a time.
_MEANT_TWICE = {"had", "oh", "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"}


_SPELLED_OUT = 4  # letters; fewer could be a list, such as "A, B, C"
# The speech model doesn't know this word, and writes "Nutterpad", "natapad", "Natto Pad" or "Netopad". In two words,
# it needs both of the letters t, as "Nate" and "NATO" can come before "pad".
_HEARD_AS = {"Natterpad": r"n[aeu](?:tt?(?:er|or|[aeo]h?)|tt(?:er|or|[ao]h?)[ -])pad"}


def _spelling_pattern(name: str) -> str:
    """Match a name in any case, also split up as in "What's app" or "S.C.O.S", or spelled out as "S -C, -O -S"."""
    letters = r"[.'’ -]?".join(map(re.escape, name))
    if len(name) >= _SPELLED_OUT and name.isalnum():
        letters = f"(?:{letters}|{r"[.,'’ -]{1,3}".join(name)})"
    if name in _HEARD_AS:
        letters = f"(?:{letters}|{_HEARD_AS[name]})"
    return rf"(?<![A-Za-z])(?<![A-Za-z]['’]){letters}(?![A-Za-z])"


def _heard_pattern(form: str) -> str:
    """Match what the user says a name is heard as, in any case and only as whole words."""
    words = "[ -]+".join(map(re.escape, form.split()))
    return rf"(?<!\w)(?<!\w['’]){words}(?!\w)"


@lru_cache(maxsize=1)
def _spellings(entries: tuple[Name, ...]) -> tuple[re.Pattern[str], list[str]]:
    """One pattern for all, so that no name is changed again by what another is heard as. The longest is tried first."""
    found = [(len(entry.name), _spelling_pattern(entry.name), entry.name) for entry in entries]
    found += [(len(form), _heard_pattern(form), entry.name) for entry in entries for form in entry.heard]
    found.sort(key=lambda item: -item[0])
    return (re.compile("|".join(f"({pattern})" for _, pattern, _ in found), re.IGNORECASE),
            [name for *_, name in found])


def spell_names(text: str) -> str:
    entries = load()
    if not entries:
        return text
    pattern, names = _spellings(entries)
    return pattern.sub(lambda match: names[match.lastindex - 1], text)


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
    return spell_names(screen + separator + added)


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
    bare = _bare(text)
    if not bare or bare != _bare(previous) or bare in _MEANT_TWICE:
        return False
    spelled_letter = len(bare) == 1 and bare not in {"a", "i"}
    return not spelled_letter and not any(char.isdigit() for char in bare)


def _bare(text: str) -> str:
    return re.sub(r"[^a-z0-9']", "", text.lower().replace("’", "'"))
