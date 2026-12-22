"""Watches the keypad's battery between phrases, and warns when it is nearly empty."""
import logging
import threading
import time
from collections.abc import Callable

from .battery import LOW, NEARLY_EMPTY, Battery
from .charging import Charge
from .popup import NOTICE_SECONDS, Popup, notice

log = logging.getLogger(__name__)

_WARN_AT = (NEARLY_EMPTY, LOW)  # percent, lowest first
_CHARGED = 20  # it must have been charged, even if we never saw it happen
_EVERY, _CHARGING_EVERY = 600.0, 60.0  # seconds
_AT_MOST = 50.0  # seconds between two readings
_SETTLE = 2.0  # after a phrase, so that a quick second one is left in peace


class Warnings:
    """Decides when to warn: once at each level, and again only after charging."""

    def __init__(self) -> None:
        self._warned = 101

    def due(self, battery: Battery) -> bool:
        if battery.charging or battery.percent >= _CHARGED:
            self._warned = 101
            return False
        level = next((level for level in _WARN_AT if battery.percent <= level), None)
        if level is None or level >= self._warned:
            return False
        self._warned = level
        return True


class BatteryMonitor:
    """Reads the level after a phrase, when the keypad is awake, or else every ten minutes. Oftener on the charger."""

    def __init__(self, ask: Callable[[], Battery | None], busy: Callable[[], bool], popup: Popup,
                 on_level: Callable[[Battery], None] = lambda _battery: None) -> None:
        self._ask = ask
        self._busy = busy
        self._popup = popup
        self._on_level = on_level
        self._warnings = Warnings()
        self._charge = Charge()
        self._charging = False
        self._phrase_done = threading.Event()
        self._read_at: float | None = None
        self._warned_at = float("-inf")

    def start(self) -> None:
        threading.Thread(target=self._run, name="battery", daemon=True).start()

    def phrase_done(self) -> None:
        self._phrase_done.set()

    @property
    def warning(self) -> bool:
        """True while the warning is on show."""
        return time.monotonic() - self._warned_at < NOTICE_SECONDS

    def _run(self) -> None:
        while True:
            try:
                self.check()
            except Exception as err:
                log.warning("the battery check failed: %s", type(err).__name__)
            self._phrase_done.wait(_CHARGING_EVERY if self._charging else _EVERY)
            self._phrase_done.clear()
            time.sleep(_SETTLE)
            while self._busy():  # such as a long phrase that is still being typed
                time.sleep(_SETTLE)

    def check(self) -> None:
        now = time.monotonic()
        if self._busy() or (self._read_at is not None and now - self._read_at < _AT_MOST):
            return
        try:
            battery = self._ask()
        except OSError as err:  # no permission, or no keypad: there is simply no level
            log.debug("no battery level: %s", err)
            return
        if battery is None:
            return
        self._read_at, self._charging = now, battery.charging
        battery = self._charge.note(battery, time.time())  # monotonic stops while Linux sleeps
        self._popup.battery = battery
        self._on_level(battery)
        if not self._busy() and self._warnings.due(battery):
            self._warned_at = now
            self._popup.show(notice(f"Keypad battery is at {battery.percent}%. Charge it soon."))
