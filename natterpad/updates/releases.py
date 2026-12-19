"""Asks GitHub for the newest release."""
from ..version import CURRENT
from .download import fetch_small
from .errors import Missing
from .manifest import FILE_NAME, LARGEST_MANIFEST, Release, read
from .trust import PUBLIC_KEYS, REPOSITORY

# GitHub leaves drafts and pre-releases out of "latest".
_LATEST = f"{REPOSITORY}/releases/latest/download/{FILE_NAME}"


def can_update() -> bool:
    return bool(PUBLIC_KEYS)


def find_newer() -> Release | None:
    """The newest release, if it is newer than this copy. Its signature has been checked."""
    try:
        data = fetch_small(_LATEST, LARGEST_MANIFEST) if can_update() else b""
    except Missing:
        return None  # nothing has been released yet
    release = read(data)
    return release if release.version > CURRENT else None
