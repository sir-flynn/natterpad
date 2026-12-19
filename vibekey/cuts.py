"""Keeps words cancelled with F14 out of the reviewed phrase."""
import re
from difflib import SequenceMatcher

Cut = tuple[int, str]  # how many on-screen words came before it, and the word


def add_cut(cuts: list[Cut], before: int, word: str) -> list[Cut]:
    """Record a cancelled word, keeping cuts in the order they were spoken."""
    earlier = [cut for cut in cuts if cut[0] <= before]
    later = [(before, text) for position, text in cuts if position > before]
    return [*earlier, (before, word), *later]


def remove_cuts(reviewed: str, screen: str, cuts: list[Cut]) -> str:
    """Drop the reviewed words that line up with the cancelled ones."""
    if not cuts:
        return reviewed
    heard = [(word, False) for word in screen.split()]
    for position, word in reversed(cuts):
        heard.insert(position, (word, True))
    words = reviewed.split()
    matcher = SequenceMatcher(None, [_bare(word) for word, _ in heard], [_bare(word) for word in words],
                              autojunk=False)
    unwanted: set[int] = set()
    for _tag, i1, i2, j1, j2 in matcher.get_opcodes():
        cancelled = [cut for _, cut in heard[i1:i2]]
        if cancelled and all(cancelled):
            unwanted.update(range(j1, j2))
        else:
            unwanted.update(j for j, cut in zip(range(j1, j2), cancelled) if cut)
    return " ".join(word for index, word in enumerate(words) if index not in unwanted)


def _bare(word: str) -> str:
    return re.sub(r"[^a-z0-9]", "", word.lower())
