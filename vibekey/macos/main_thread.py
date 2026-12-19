"""Runs something on the main thread, which the menu and the global keys belong to."""
from collections.abc import Callable
from concurrent.futures import Future

from PyObjCTools import AppHelper


def on_main_thread[Result](action: Callable[[], Result]) -> Result:
    """Waits for the answer, and raises what the action raises. Not for use on the main thread."""
    future: Future[Result] = Future()

    def run() -> None:
        try:
            future.set_result(action())
        except Exception as err:
            future.set_exception(err)

    AppHelper.callAfter(run)
    return future.result()
