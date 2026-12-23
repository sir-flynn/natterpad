"""Tells whether the user has locked the screen or changed to another user. A room must not be recorded then."""
import Quartz

_LOCKED = "CGSSessionScreenIsLocked"  # only there while it is locked
_ON_SCREEN = "kCGSSessionOnConsoleKey"  # false while another user is


def is_away() -> bool:
    session = Quartz.CGSessionCopyCurrentDictionary() or {}
    return bool(session.get(_LOCKED)) or not session.get(_ON_SCREEN, True)
