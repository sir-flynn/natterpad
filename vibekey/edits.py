"""Finds the few places where two versions of a phrase differ."""
import os
import re
from difflib import SequenceMatcher
from typing import NamedTuple

_LARGEST = 24  # an edit inside the text is made in one go, so it has to be quick
_WORDS = re.compile(r"\s*\S+|\s+")


class Edit(NamedTuple):
    """Replace old[start:end] with `new`."""
    start: int
    end: int
    new: str

    @property
    def size(self) -> int:
        return self.end - self.start + len(self.new)


def find_edits(old: str, new: str) -> list[Edit]:
    """What to change, last place first, so that earlier positions stay right."""
    before, after = _WORDS.findall(old), _WORDS.findall(new)
    edits = []
    start = 0
    for tag, i1, i2, j1, j2 in SequenceMatcher(None, before, after, autojunk=False).get_opcodes():
        one_each = tag == "replace" and i2 - i1 == j2 - j1
        pairs = zip(before[i1:i2], after[j1:j2]) if one_each else [("".join(before[i1:i2]), "".join(after[j1:j2]))]
        for removed, added in pairs:
            if removed != added:
                edits.append(_trim(Edit(start, start + len(removed), added), removed))
            start += len(removed)
    return edits[::-1]


def worth_moving_for(edits: list[Edit], old: str, new: str) -> bool:
    """False when retyping the end is as good, or an edit inside the text is too large to be quick."""
    same = len(os.path.commonprefix([old, new]))
    retyping = len(old) + len(new) - 2 * same
    inside = [edit for edit in edits if edit.end < len(old)]
    return bool(inside) and max(edit.size for edit in inside) <= _LARGEST \
        and sum(edit.size for edit in edits) * 2 <= retyping


def _trim(edit: Edit, removed: str) -> Edit:
    """Leave alone the letters that a changed word keeps at either end."""
    start, end, added = edit
    head = len(os.path.commonprefix([removed, added]))
    removed, added = removed[head:], added[head:]
    tail = len(os.path.commonprefix([removed[::-1], added[::-1]]))
    return Edit(start + head, end - tail, added[:len(added) - tail])
