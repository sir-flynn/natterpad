"""The key for the computer's own microphone, which the desktop watches for us. See shortcut_portal.py."""
import json
import logging
import threading
from collections.abc import Callable

from .. import consent, settings
from ..settings import NO_KEY, keyboard_key
from .helper import Helper, script
from .other_input import HelperOtherInput, is_combination
from .programs import APP_ID
from .tray import HelperTray

log = logging.getLogger(__name__)

_SETTING = "keyboard-key"
_RETRY_SECONDS = 10.0  # and then twice as long each time
_MOST_TRIES = 4  # as the desktop may show its window for a moment at each
_MISSING = ("This desktop can't pass a talk key on to Natterpad, so only a Vibe Key works here. It needs the "
            "GlobalShortcuts portal, which GNOME 48 and KDE Plasma have, and the system package python3-gi.")
_UNKNOWN = ("The desktop doesn't know Natterpad as an app, so it can't pass a talk key on. Restart Natterpad. If that "
            "doesn't help, look in its log.")
_AGAIN = " If you had chosen a microphone for it, choose that again too."
_SILENT = ("The desktop doesn't pass {key} on. It may want to ask you about that key again. In Natterpad's settings, "
           f"choose Off and then your key.{_AGAIN}")
_FAULTS = {"missing": _MISSING, "unknown": _UNKNOWN, "slow": _SILENT, "lost": _SILENT}


class KeyboardKey:
    """Follows the setting. Losing the key for any reason ends the phrase that it started."""

    def __init__(self, on_press: Callable[[], None], on_release: Callable[[], None], tray: HelperTray,
                 say: Callable[[str], None], other_input: HelperOtherInput) -> None:
        self._on_press, self._on_release = on_press, on_release
        self._tray, self._say = tray, say
        self._other_input = other_input
        self._key = NO_KEY  # the one that is asked for
        self._asking = False  # the user has just chosen it, so the desktop may show its window
        self._lost = self._told = False
        self._failed = 0  # tries since the key last worked
        self._helper = Helper("keyboard key", (*script("shortcut_portal.py"), APP_ID), self._hear, self._ended)

    def start(self) -> None:
        """The desktop's window must not open at login, so this only uses a key that it has agreed to before.

        A key from the environment can't be chosen in the settings, so the desktop may ask about that one, once.
        """
        self._use(keyboard_key(), ask=settings.overridden(_SETTING) and not consent.shortcut())

    def follow_setting(self) -> bool:
        """The user has just chosen, so the desktop may ask."""
        if keyboard_key() != self._key:
            self._failed = 0
            self._use(keyboard_key(), ask=True)
        return True

    def _use(self, key: str, ask: bool) -> None:
        self._on_release()
        self._other_input.lend(None)
        self._tray.change(keyboard_key="", **({"problem": ""} if self._told else {}))
        self._told = False
        self._key, self._asking = key, ask
        if key == NO_KEY:
            self._helper.send({})
            consent.forget()
            return
        if not ask and not self._agreed():
            self._closed("unasked")
        elif self._helper.start():
            self._helper.send({"key": key, "ask": ask})
        else:
            self._closed("missing")

    def _hear(self, line: str) -> None:
        """Never raises, as the release of the key would then not be heard either."""
        try:
            self._obey(line)
        except Exception:
            log.exception("news of the keyboard key could not be used")
            self._on_release()

    def _obey(self, line: str) -> None:
        match json.loads(line):
            case {"event": "press"}:
                self._on_press()
            case {"event": "release"}:
                self._on_release()
            case {"event": "others", "number": int(number), "at": at}:
                self._other_input.hear(number, at)
            case {"event": "key", "key": str(key), "name": str(name)} if key == self._key:
                self._works(name)
            case {"event": "unregistered", "error": str(error)}:
                log.warning("the desktop doesn't know Natterpad as an app: %s", error)
            case {"event": "closed", "key": str(key), "why": str(why)} if key == self._key:
                self._closed(why)

    def _works(self, name: str) -> None:
        """The desktop may know the key by another name, or the user may have picked another one there."""
        self._lost, self._failed = False, 0
        consent.note_shortcut(self._key, name)
        self._other_input.lend(None if is_combination(name) else self._helper.send)
        self._tray.change(keyboard_key=name)
        log.info("the desktop passes on the keyboard key")
        if self._asking:
            self._asking = False
            self._say(f"Hold {name} to talk.")

    def _closed(self, why: str) -> None:
        self._on_release()
        self._other_input.lend(None)
        self._tray.change(keyboard_key="")
        if self._key == NO_KEY:
            return
        self._failed += 1
        if why in _FAULTS and self._agreed() and self._failed < _MOST_TRIES:
            self._try_again()
            return
        self._lost = False
        log.warning("the keyboard key can't be used: %s", why)
        if why in _FAULTS:  # so the user hasn't said no, and what was agreed to is kept
            self._tell(_FAULTS[why].format(key=self._key))
        elif settings.overridden(_SETTING):
            consent.note_shortcut(self._key, "")  # so that it isn't asked for again at each start
            self._tell(f"The desktop was not allowed to pass {self._key} on. To be asked again, choose the key in "
                       f"Natterpad's settings instead of in {settings.Setting.variable(_SETTING)}.")
        elif why == "refused":
            settings.change(_SETTING, NO_KEY)
            self._tell(f"The desktop was not allowed to pass {self._key} on, so that key is off again.")
        else:
            consent.forget_shortcut()
            self._tell(f"The desktop has to ask you about {self._key} again. In Natterpad's settings, choose Off "
                       f"and then your key.{_AGAIN}")

    def _agreed(self) -> bool:
        """Whether the desktop has agreed to this key before, so that it won't ask again."""
        known = consent.shortcut()
        return bool(known and known[0] == self._key and known[1])

    def _tell(self, text: str) -> None:
        self._told = True
        self._tray.change(problem=text)
        self._say(text)

    def _ended(self) -> None:
        """The helper has stopped, though nobody told it to."""
        self._closed("lost")

    def _try_again(self) -> None:
        """Such as when the desktop's portal restarts. It has agreed already, so it won't ask."""
        if not self._lost:  # said once, however often it is tried again
            self._lost = True
            log.warning("the desktop no longer passes on the keyboard key; trying again")
        lost, wait = self._key, _RETRY_SECONDS * 2 ** (self._failed - 1)
        timer = threading.Timer(wait, lambda: self._lost and self._key == lost and self._use(lost, ask=False))
        timer.daemon = True
        timer.start()
