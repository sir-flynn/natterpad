"""Deletes from the files of suggestions what is no longer asked or needed, as they can hold words that the user said
and names of people."""
import json
import time

from .files import replace_file
from .open_questions import for_each
from .settings import is_on
from .suggestion_store import KEPT, LONGEST_FILE, SHOWN, SuggestionStore
from .user_files import lock


def delete_old() -> None:
    """Only what is certainly too old, or Natterpad's own questions once they aren't wanted. What can't be read or
    understood stays as it is, as the user's answers are in there. Raises OSError if it can't be done now."""
    for_each(_delete_old)


def _delete_old(store: SuggestionStore) -> None:
    if _without_old(store) is None:
        return
    with lock(store.file()):
        if (left := _without_old(store)) is not None:  # an answer or another question may have come meanwhile
            replace_file(store.file(), left)


def _without_old(store: SuggestionStore) -> str | None:
    """What should be in the file instead, or None if it is fine."""
    path = store.file()
    if not path.is_file() or path.stat().st_size > LONGEST_FILE:
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        asking = is_on("learn")
        waiting, refused = ([(row, store.kind(*row)) for row in data[key]] for key in ("waiting", "refused"))
        left = {"waiting": [row for row, one in waiting
                            if not _has_passed(one.at, KEPT) and (asking or not one.is_own)],
                "refused": [row for row, one in refused if one.is_own or not _has_passed(one.at, KEPT)],
                "last": [0.0, ""] if data["last"][1] and _has_passed(data["last"][0], SHOWN) else data["last"]}
    except (ValueError, TypeError, LookupError, AttributeError, ArithmeticError, RecursionError):
        return None
    return json.dumps(left) if left != data else None


def _has_passed(at: float, seconds: float) -> bool:
    """Never for a time that is still to come, as the clock can be wrong for a moment."""
    return time.time() - at >= seconds
