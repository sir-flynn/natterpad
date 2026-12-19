"""Which words the correction changed."""
from difflib import SequenceMatcher

Run = tuple[str, bool]  # some text, and whether it was changed


def mark_changes(old: str, new: str) -> list[Run]:
    """The new text in pieces, with the words that were not in the old text marked."""
    changed = {index for _, _, j1, j2 in _changes(old, new) for index in range(j1, j2)}
    runs: list[Run] = []
    for index, word in enumerate(new.split()):
        if index:
            runs.append((" ", {index - 1, index} <= changed))  # one mark over neighbouring words
        runs.append((word, index in changed))
    return runs


def count_changed(old: str, new: str) -> int:
    """Characters of the old words that were replaced or dropped."""
    words = old.split()
    return sum(len(word) for i1, i2, _, _ in _changes(old, new) for word in words[i1:i2])


def _changes(old: str, new: str) -> list[tuple[int, int, int, int]]:
    codes = SequenceMatcher(None, old.split(), new.split(), autojunk=False).get_opcodes()
    return [spans for tag, *spans in codes if tag != "equal"]
