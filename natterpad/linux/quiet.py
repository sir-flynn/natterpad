"""Asks the running service for a moment between phrases, and which version it is. See quiet_server.py."""
import contextlib
import os
import socket
from collections.abc import Iterator
from pathlib import Path

from ..updates.errors import UpdateError

PAUSE = b"pause\n"
ANSWER_SECONDS = 5.0
_LONGEST_WAIT = 660.0  # a phrase can last ten minutes


def socket_path() -> Path:
    return Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}", "natterpad.sock")


def running_version() -> str | None:
    """The version of the service, once it is ready. None if it doesn't answer."""
    try:
        with _connect() as connection, connection.makefile() as answers:
            return answers.readline().strip()
    except OSError:
        return None


@contextlib.contextmanager
def quiet() -> Iterator[None]:
    """Waits for the phrase in progress, then keeps new ones from starting. Does nothing if no service answers."""
    try:
        connection = _connect()
    except OSError:
        yield
        return
    with connection:
        with connection.makefile() as answers:
            answers.readline()
            connection.sendall(PAUSE)
            connection.settimeout(_LONGEST_WAIT)
            try:
                answers.readline()
            except TimeoutError:
                raise UpdateError("Natterpad is still dictating. Try again later.") from None
        yield


def _connect() -> socket.socket:
    connection = socket.socket(socket.AF_UNIX)
    connection.settimeout(ANSWER_SECONDS)
    try:
        connection.connect(str(socket_path()))
    except OSError:
        connection.close()
        raise
    return connection
