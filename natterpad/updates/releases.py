"""Asks GitHub for the newest release."""
from ..version import CURRENT
from . import trust
from .download import fetch_small
from .errors import Missing
from .manifest import FILE_NAME, LARGEST_MANIFEST, Release, read


def can_update() -> bool:
    return bool(trust.PUBLIC_KEYS)


def find_newer() -> Release | None:
    """The newest release, if it is newer than this copy. Its signature has been checked."""
    latest = f"{trust.REPOSITORY}/releases/latest/download/{FILE_NAME}"  # never a draft or a pre-release
    try:
        data = fetch_small(latest, LARGEST_MANIFEST) if can_update() else b""
    except Missing:
        return None  # nothing has been released yet
    release = read(data)
    return release if release.version > CURRENT else None
