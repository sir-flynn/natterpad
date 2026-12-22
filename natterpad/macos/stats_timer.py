"""The timer that keeps the stats window up to date."""
from collections.abc import Callable

import objc
from Foundation import NSObject, NSTimer

from ..desktop.stats_watch import CHECK_SECONDS


class StatsTimer(NSObject):
    """The delegate of the window, so that it stops when that closes. Used on the main thread only."""

    timer = objc.ivar()
    action = objc.ivar()

    @objc.python_method
    def start(self, action: Callable[[], None]) -> None:
        """action must never raise."""
        self.stop()
        self.action = action
        self.timer = NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
            CHECK_SECONDS, self, "tick:", None, True)

    @objc.python_method
    def stop(self) -> None:
        if self.timer:
            self.timer.invalidate()
        self.timer = self.action = None

    def tick_(self, _timer) -> None:
        self.action()

    def windowWillClose_(self, _notification) -> None:
        self.stop()
