"""Deletes from the file of suggestions what is no longer asked or needed, as it can hold words that the user said."""
import json
import time

from .files import replace_file
from .settings import is_on
from .suggestions import KEPT, LONGEST_FILE, SHOWN, Suggestion, lock, suggestions_file


def delete_old() -> None:
    """Only what is certainly too old, or Natterpad's own questions once they aren't wanted. What can't be read or
    understood stays as it is, as the user's answers are in there. Raises OSError if it can't be done now."""
    if _without_old() is None:
        return
    with lock():
        if (left := _without_old()) is not None:  # an answer or another question may have come meanwhile
            replace_file(suggestions_file(), left)


def _without_old() -> str | None:
    """What should be in the file instead, or None if it is fine."""
    path = suggestions_file()
    if not path.is_file() or path.stat().st_size > LONGEST_FILE:
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        asking = is_on("learn")
        left = {"waiting": [row for row in data["waiting"] if not _is_old(row) and (asking or not _is_own(row))],
                "refused": [row for row in data["refused"] if _is_own(row) or not _is_old(row)],
                "last": [0.0, ""] if data["last"][1] and _has_passed(data["last"][0], SHOWN) else data["last"]}
    except (ValueError, TypeError, LookupError, AttributeError, ArithmeticError, RecursionError):
        return None
    return json.dumps(left) if left != data else None


def _is_own(row: list) -> bool:
    return Suggestion(*row).is_own


def _is_old(row: list) -> bool:
    return _has_passed(Suggestion(*row).at, KEPT)


def _has_passed(at: float, seconds: float) -> bool:
    """Never for a time that is still to come, as the clock can be wrong for a moment."""
    return time.time() - at >= seconds
