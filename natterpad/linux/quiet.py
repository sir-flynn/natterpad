"""Lets `natterpad update` ask the running service for a moment between phrases, and which version it is.

The service answers on a socket that only this user can open. No new phrase starts while the
other end holds the connection, so a command that is killed can't leave dictation paused.
"""
import contextlib
import logging
import os
import select
import socket
import threading
from collections.abc import Iterator
from pathlib import Path

from ..sessions import Sessions
from ..updates.errors import UpdateError
from ..version import VERSION

log = logging.getLogger(__name__)

_PAUSE = b"pause\n"
_PAUSED = b"paused\n"
_POLL = 0.1
_ANSWER_SECONDS = 5.0
_LONGEST_WAIT = 660.0  # a phrase can last ten minutes


def _path() -> Path:
    return Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}", "natterpad.sock")


def serve(sessions: Sessions) -> None:
    """Only one copy runs at a time, so a socket that is already there was left by one that has ended."""
    _path().unlink(missing_ok=True)
    server = socket.socket(socket.AF_UNIX)
    server.bind(str(_path()))
    server.listen()
    threading.Thread(target=_serve, args=(server, sessions), name="quiet", daemon=True).start()


def _serve(server: socket.socket, sessions: Sessions) -> None:
    while True:
        connection, _ = server.accept()
        with connection:
            try:
                _answer(connection, sessions)
            except OSError as err:
                log.debug("the other end has gone: %s", type(err).__name__)


def _answer(connection: socket.socket, sessions: Sessions) -> None:
    connection.settimeout(_ANSWER_SECONDS)
    connection.sendall(f"{VERSION}\n".encode())
    if connection.recv(len(_PAUSE)) != _PAUSE:
        return
    connection.settimeout(None)
    try:
        while not sessions.pause():
            if select.select([connection], [], [], _POLL)[0]:
                return
        connection.sendall(_PAUSED)
        connection.recv(1)  # returns when the other end lets go
    finally:
        sessions.resume()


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
            connection.sendall(_PAUSE)
            connection.settimeout(_LONGEST_WAIT)
            try:
                answers.readline()
            except TimeoutError:
                raise UpdateError("Natterpad is still dictating. Try again later.") from None
        yield


def _connect() -> socket.socket:
    connection = socket.socket(socket.AF_UNIX)
    connection.settimeout(_ANSWER_SECONDS)
    try:
        connection.connect(str(_path()))
    except OSError:
        connection.close()
        raise
    return connection
