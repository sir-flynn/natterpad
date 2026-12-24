"""Which microphone, other than the keypad's, the user has agreed to, and whether they were asked.

Its name can hold a person's, so it is saved in a file of its own that only this user can read, and is never logged.
"""
import json
import logging
from pathlib import Path
from typing import NamedTuple

from filelock import FileLock

from . import settings
from .files import replace_file
from .stats import load as load_stats
from .usual_voice import VOICE_FILE

log = logging.getLogger(__name__)

SUGGESTED_KEYS = ("F9", "F8", "F10")  # the first that has no other job is in the question
_SETTING = "keyboard-key"
_NAME_LENGTH = 80  # as Windows refuses a long text beside its icon
_LOCK_SECONDS = 1.0


class Microphone(NamedTuple):
    id: str  # what the system calls it
    name: str  # what people call it


class NotOpened(Exception):
    """No microphone was opened. The text says why, and is for the user."""


class NewMicrophone(NotOpened):
    """The user didn't know yet that this one would be used."""


class MissingMicrophone(NotOpened):
    """The one that the user chose is not there. Another one is never taken instead."""

    def __init__(self, microphone: Microphone) -> None:
        super().__init__(f"{shorten(microphone.name)} is not connected. "
                         "Plug it in, or choose another microphone in the settings.")


def microphone_file() -> Path:
    return settings.config_dir() / "microphone.json"


def shorten(name: str) -> str:
    return name if len(name) <= _NAME_LENGTH else name[:_NAME_LENGTH - 1] + "…"


def check(microphone: Microphone) -> None:
    """To be called before each time that it is opened. Raises NewMicrophone unless it was agreed to."""
    if (known := agreed()) and known.id == microphone.id:
        return
    try:
        _change(agreed=microphone)
    except OSError as err:
        log.warning("the choice of microphone could not be saved: %s", type(err).__name__)
        raise NewMicrophone("The choice of microphone could not be saved, so it is not used.") from None
    raise NewMicrophone(f"Now using {shorten(microphone.name)}. Hold again to talk.")


def agreed() -> Microphone | None:
    return _microphone("agreed")


def chosen() -> Microphone | None:
    """The only one that the user wants, or None for the one in the system's sound settings."""
    return _microphone("chosen")


def choose(microphone: Microphone | None) -> None:
    """Raises OSError if that can't be saved. Whoever picks one knows that it will be used."""
    _change(chosen=microphone, **({"agreed": microphone} if microphone else {}))


def offered() -> Microphone | None:
    """The one that the question is about, until it is answered."""
    return _microphone("offered")


def note_keypad() -> None:
    """The AU05 is there, so nobody has to be asked about another microphone."""
    _try_change(keypad=True)


def offer(microphone: Microphone) -> bool:
    """Whether to ask about this microphone now: once, and only if no AU05 was ever seen and nothing is chosen."""
    saved = _load()
    if saved.get("asked") or saved.get("keypad") or settings.overridden(_SETTING) \
            or _SETTING in settings.saved() or _used_before():
        return False
    return _try_change(asked=True, offered=microphone)


def accept() -> None:
    """Yes to the question. Raises ValueError or OSError if that can't be saved, and then nothing has changed."""
    microphone, key = offered(), suggested_key()
    if microphone and key:
        before = agreed()
        _change(agreed=microphone, offered=None)
        try:
            settings.change(_SETTING, key)
        except (OSError, ValueError):
            _try_change(agreed=before, offered=microphone)  # the key is still off, and the question still open
            raise


def decline() -> None:
    _change(offered=None)


def suggested_key() -> str | None:
    used = settings.get("talk-key"), settings.get("cancel-key")
    return next((key for key in SUGGESTED_KEYS if key not in used), None)


def shortcut() -> tuple[str, str] | None:
    """On Linux: the key that was chosen here, and the one that the desktop then agreed to, in its own words."""
    match _load().get("shortcut"):
        case [str(key), str(name)]:
            return key, name
    return None


def note_shortcut(key: str, name: str) -> None:
    _try_change(shortcut=(key, name))


def forget_shortcut() -> None:
    """The desktop would have to ask again."""
    _try_change(shortcut=None)


def forget() -> None:
    """No key uses another microphone any more, so its name is not kept."""
    if any(_load().get(name) for name in ("agreed", "chosen", "offered", "shortcut")):
        _try_change(agreed=None, chosen=None, offered=None, shortcut=None)


def _used_before() -> bool:
    """Before this file existed, only an AU05 could be dictated into."""
    try:
        return VOICE_FILE.exists() or bool(load_stats()["days"])
    except (OSError, ValueError, RecursionError):  # there are stats, though damaged
        return True


def _microphone(role: str) -> Microphone | None:
    match _load().get(role):
        case [str(id), str(name)]:
            return Microphone(id, name)
    return None


def _load() -> dict:
    """Nothing if it is damaged, so that nothing is agreed to either."""
    try:
        data = json.loads(microphone_file().read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def _try_change(**news: object) -> bool:
    try:
        _change(**news)
    except OSError as err:
        log.warning("what is known about the microphones could not be saved: %s", type(err).__name__)
        return False
    return True


def _change(**news: object) -> None:
    path = microphone_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    with FileLock(path.with_suffix(".lock"), timeout=_LOCK_SECONDS):
        old = _load()
        new = {name: value for name, value in {**old, **news}.items() if value is not None}
        if new == old:
            return
        replace_file(path, json.dumps(new))
