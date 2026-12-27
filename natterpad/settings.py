"""The user's settings, saved as JSON next to their names. NATTERPAD_ environment variables win."""
import json
import logging
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

log = logging.getLogger(__name__)

WINDOWS = sys.platform == "win32"
MACOS = sys.platform == "darwin"
# Keys that can be given a job. Windows and macOS don't say which keyboard sent a key, so there
# it has to be one that is not needed for typing. On a Mac, F21 to F24 don't exist, and
# PrintScreen, ScrollLock and Pause arrive as F13, F14 and F15.
_LAST_F_KEY = 20 if MACOS else 24
_OTHER_KEYS = (("Insert",) if MACOS else ("Pause", "ScrollLock", "Insert") if WINDOWS
               else ("Pause", "ScrollLock", "Insert", "Escape", "PrintScreen"))
_KEYBOARD_KEYS = tuple(key for key in _OTHER_KEYS if key not in ("Escape", "PrintScreen"))  # other apps need those
_F_KEYS = tuple(f"F{number}" for number in range(1, _LAST_F_KEY + 1))
NO_KEY = "none"
_KEYPAD_KEYS = ("F13", "F14")  # its buttons send these, whatever job they are given here
KEY_SETTINGS = ("talk-key", "cancel-key", "keyboard-key")
OFF = "off"
UNCHANGED = "unchanged"
_MOST_MINUTES = 1440
_last_good: dict[Path, dict] = {}


def config_dir() -> Path:
    if WINDOWS:
        return Path(os.environ["APPDATA"], "Natterpad")
    if MACOS:
        return Path.home() / "Library/Application Support/Natterpad"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config", "natterpad")


def settings_file() -> Path:
    return config_dir() / "settings.json"


def _one_of(*choices: str) -> Callable[[str], str]:
    def parse(value: str) -> str:
        for choice in choices:
            if value.casefold() == choice.casefold():
                return choice
        raise ValueError(f"choose one of: {', '.join(choices)}")
    return parse


def _key(*others: str) -> Callable[[str], str]:
    """An F key, or one of these."""
    def parse(value: str) -> str:
        try:
            return _one_of(*_F_KEYS, *others)(value)
        except ValueError:
            raise ValueError(f"choose {_F_KEYS[0]} to {_F_KEYS[-1]}, {', '.join(others)}") from None
    return parse


def _keyboard_key(value: str) -> str:
    value = _key(*_KEYBOARD_KEYS, NO_KEY)(value)
    if value in _KEYPAD_KEYS:
        raise ValueError(f"the keypad sends {value}, and it must not open another microphone. Choose another key")
    return value


def _text(value: str) -> str:
    if not value.strip() or not value.isprintable():
        raise ValueError("it can't be empty")
    return value.strip()


def _display(value: str) -> str:
    value = _one_of("live", "popup")(value)
    if MACOS and value == "popup":
        raise ValueError("the pop-up is not on the Mac yet, so only live works")
    return value


def _switch(value: str) -> str:
    if value.casefold() in {"1", "on", "yes", "true"}:
        return "on"
    if value.casefold() in {"0", "off", "no", "false"}:
        return "off"
    raise ValueError("choose on or off")


def _minutes(value: str) -> str:
    if value.casefold() == OFF:
        return OFF
    if not value.isascii() or not value.isdigit() or not 1 <= int(value) <= _MOST_MINUTES:
        raise ValueError(f"choose 1 to {_MOST_MINUTES} minutes, or off")
    return str(int(value))


@dataclass(frozen=True)
class Setting:
    default: str
    parse: Callable[[str], str]
    help: str

    @staticmethod
    def variable(name: str) -> str:
        return "NATTERPAD_" + name.upper().replace("-", "_")


AUTOMATIC = "automatic"
SETTINGS = {
    "talk-key": Setting("F13", _key(*_OTHER_KEYS), "hold this key to dictate"),
    "cancel-key": Setting("F14", _key(*_OTHER_KEYS, NO_KEY), "press this key to delete the previous word"),
    # Until the user chooses a key here, no microphone but the keypad's can be opened.
    "keyboard-key": Setting(NO_KEY, _keyboard_key, "hold this key to dictate into the computer's own microphone"),
    "correction": Setting("on", _switch, "check each phrase again when the key is released"),
    "display": Setting("live" if MACOS else "popup", _display, "live types as you talk" if MACOS
                       else "popup shows words first, live types as you talk"),
    "language": Setting("english", _one_of("english", "american"), "english for British spelling, or american"),
    "email": Setting("on", _switch, "put the greeting and sign-off of an email on their own lines"),
    "times": Setting("on", _switch, "write \"tomorrow at 1849\" as 18:49"),
    "learn": Setting("off", _switch, "ask to keep a word that you often say twice"),
    "stats": Setting("on", _switch, "count words and time, never what was said"),
    "mind": Setting("off", _switch, "also measure your hesitation and word variety, as numbers"),
    "updates": Setting("on", _switch, "ask GitHub once a day if there is a new version"),
    "device": Setting(AUTOMATIC, _one_of(AUTOMATIC, "cuda", "cpu"), "cuda for an NVIDIA GPU, or cpu"),
    "model": Setting(AUTOMATIC, _text, "faster-whisper model name or Hugging Face repo"),
    "compute": Setting(AUTOMATIC, _text, "CTranslate2 compute type, such as int8"),
    "gpu-sleep": Setting("5", _minutes, "minutes without dictation until GPU memory is freed, or off"),
}

if not MACOS:  # the Mac app can't talk to the keypad yet, or tell its dial from other arrow keys
    SETTINGS["lights"] = Setting("on", _one_of("on", "keys", OFF, UNCHANGED),
                                 "on, off, keys to light each key only when it is used, or unchanged")
    SETTINGS["light-level"] = Setting("high", _one_of("low", "high", "max"),
                                      "brightness when lights is on: low, high or max")
    SETTINGS["talk-light"] = Setting("on", _switch, "brighter lights while you dictate, when lights is on")
    SETTINGS["dial"] = Setting("word", _one_of("word", "letter"), "how far one click of the dial moves the cursor")
if not WINDOWS and not MACOS:  # those take a whole phrase at once, and always show their icon
    SETTINGS["tray"] = Setting("on", _switch, "show the toad in the top bar or near the clock")
    SETTINGS["typing-speed"] = Setting("normal", _one_of("normal", "fast"), "fast may lose letters in slow apps")


def get(name: str) -> str:
    """The value in force: from the environment, then the settings file, then the default."""
    return _environment(name) or _usable(name, saved().get(name)) or SETTINGS[name].default


def chosen(name: str) -> str | None:
    """The value in force, or None when it is left to Natterpad."""
    value = get(name)
    return None if value == AUTOMATIC else value


def is_on(name: str) -> bool:
    return get(name) == "on"


def gpu_sleep_seconds() -> float | None:
    """How long the speech model may be idle before it leaves the GPU. None if it never does."""
    value = get("gpu-sleep")
    return None if value == OFF else float(value) * 60


def keys() -> tuple[str, str]:
    """The talk key and the cancel key. Never the same one."""
    talk, cancel = get("talk-key"), get("cancel-key")
    if talk == cancel:
        _warn("talk-key and cancel-key are both %s; ignoring cancel-key", talk)
        return talk, NO_KEY
    return talk, cancel


def keyboard_key() -> str:
    """The key for the computer's own microphone. Never one of the others, as the keypad must not open that."""
    key = get("keyboard-key")
    if key != NO_KEY and key in (get("talk-key"), get("cancel-key")):
        _warn("keyboard-key is %s, which already has another job; ignoring keyboard-key", key)
        return NO_KEY
    return key


def overridden(name: str) -> bool:
    return _environment(name) is not None


def saved() -> dict:
    """The settings file's contents, or the last good ones if it is damaged. Cheap, so ask each time one is needed."""
    path = settings_file()
    try:
        now = path.stat()
    except OSError:
        return {}
    return _saved(path, (now.st_ino, now.st_mtime_ns, now.st_size))


@lru_cache(maxsize=1)
def _saved(path: Path, _version: tuple[int, ...]) -> dict:
    """Read again only when the file is a different one. A slip while editing it changes nothing."""
    try:
        _last_good[path] = _read()
    except (OSError, ValueError) as err:
        log.warning("%s; using the %s", err, "settings from before that" if path in _last_good else "defaults")
    return _last_good.get(path, {})


def change(name: str, value: str) -> str:
    """Check and save one setting. Raises ValueError with advice when the value is no good."""
    value = SETTINGS[name].parse(value)
    data = {**_read(), name: value}
    _check_keys(name, data)
    _save(data)
    return value


def reset(name: str | None = None) -> None:
    """Put one setting, or all of them, back to the default."""
    if name is None:
        _save({})
        return
    data = _read()
    data.pop(name, None)
    _check_keys(name, data)
    _save(data)


def _read() -> dict:
    """Raises ValueError if the file is damaged, so that a change can't wipe the other settings."""
    path = settings_file()
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return {}
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        raise ValueError(f"{path} is damaged. Correct it, or run `natterpad settings reset` to start again")
    return data


def _check_keys(changed: str, data: dict) -> None:
    used = {name: _usable(name, data.get(name)) or SETTINGS[name].default for name in KEY_SETTINGS}
    key = used.pop(changed, NO_KEY)
    for name, other in used.items():
        if key == other != NO_KEY:
            raise ValueError(f"{key} is already used by {name}. Change that one first")


def _environment(name: str) -> str | None:
    return _usable(name, os.environ.get(Setting.variable(name)))


def _usable(name: str, value: object) -> str | None:
    if value is None or value == "":
        return None
    try:
        return SETTINGS[name].parse(str(value))
    except ValueError as err:
        _warn("ignoring %s=%r: %s", name, str(value), str(err))
        return None


@lru_cache(maxsize=64)
def _warn(message: str, *values: str) -> None:
    """Once for each problem, as settings are read again and again."""
    log.warning(message, *values)


def _save(data: dict[str, str]) -> None:
    path = settings_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)
