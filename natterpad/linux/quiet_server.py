"""Lets `natterpad update` ask the running service for a moment between phrases, and which version it is.

The service answers on a socket that only this user can open. No new phrase starts while the
other end holds the connection, so a command that is killed can't leave dictation paused.
"""
import logging
import select
import socket
import threading

from ..sessions import Sessions
from ..version import VERSION
from .quiet import ANSWER_SECONDS, PAUSE, socket_path

log = logging.getLogger(__name__)

_PAUSED = b"paused\n"
_POLL = 0.1


def serve(sessions: Sessions) -> None:
    """Only one copy runs at a time, so a socket that is already there was left by one that has ended."""
    socket_path().unlink(missing_ok=True)
    server = socket.socket(socket.AF_UNIX)
    server.bind(str(socket_path()))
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
    connection.settimeout(ANSWER_SECONDS)
    connection.sendall(f"{VERSION}\n".encode())
    if connection.recv(len(PAUSE)) != PAUSE:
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
