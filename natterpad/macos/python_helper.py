"""Runs the one helper that Python starts by running this program again."""
import re
import subprocess
from multiprocessing import resource_tracker

_TRACKER = re.compile(r"from multiprocessing\.resource_tracker import main;\s*main\((\d+)\)")


def tracker_pipe(arguments: list[str]) -> int | None:
    """The helper's pipe, or None if the arguments are anything else.

    multiprocessing.freeze_support() would also run code that another program puts there,
    with Natterpad's permissions.
    """
    *flags, switch, command = arguments if len(arguments) >= 2 else ["", ""]
    found = _TRACKER.fullmatch(command)
    expected = subprocess._args_from_interpreter_flags()  # what multiprocessing passes on
    return int(found[1]) if found and switch == "-c" and flags == expected else None


def run_python_helper(arguments: list[str]) -> bool:
    """False if the arguments are not for the helper. Otherwise returns when its work is done."""
    pipe = tracker_pipe(arguments)
    if pipe is None:
        return False
    resource_tracker.main(pipe)
    return True
