"""Downloads from GitHub: HTTPS only, from known hosts, with limits on size and time."""
import hashlib
import queue
import ssl
import threading
import time
from collections.abc import Callable, Iterator
from http.client import HTTPException
from typing import BinaryIO
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

from truststore import SSLContext

from . import trust
from .errors import Missing, Unreachable, UpdateError
from .manifest import Installer

_CHUNK = 1 << 16
_WAITING = 4  # pieces that were read but not yet used
_POLL = 0.5
_STALLED_SECONDS = 20.0
_SMALL_FILE_SECONDS = 60.0
_INSTALLER_SECONDS = 3 * 3600.0


class _KnownHosts(HTTPRedirectHandler):
    max_redirections = 5

    def redirect_request(self, req, fp, code, msg, headers, newurl) -> Request | None:
        _check(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _check(url: str) -> None:
    """The whole host part must match, so a user name or another port is refused as well."""
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.netloc not in trust.HOSTS:
        raise UpdateError("The update was sent on to an address that isn't GitHub's, so it was refused.")


def _context() -> ssl.SSLContext:
    """Checks certificates against the ones that the computer trusts, and that they are for the right host."""
    return SSLContext(ssl.PROTOCOL_TLS_CLIENT)


def _chunks(url: str, seconds: float) -> Iterator[bytes]:
    """Reads in a thread, so that the time limit holds even for a server that sends its headers a letter at a time."""
    pieces: queue.Queue[bytes | Exception] = queue.Queue(_WAITING)
    given_up = threading.Event()
    threading.Thread(target=_read, args=(url, pieces, given_up), name="download", daemon=True).start()
    deadline = time.monotonic() + seconds
    try:
        while (left := deadline - time.monotonic()) > 0:
            try:
                piece = pieces.get(timeout=left)
            except queue.Empty:
                break
            if isinstance(piece, Exception):
                raise piece
            if not piece:
                return
            yield piece
        raise Unreachable("The download took too long.")
    finally:
        given_up.set()


def _read(url: str, pieces: queue.Queue, given_up: threading.Event) -> None:
    """Ends with an empty piece, or with what went wrong."""
    def pass_on(piece: bytes | Exception) -> bool:
        while not given_up.is_set():
            try:
                pieces.put(piece, timeout=_POLL)
                return True
            except queue.Full:
                continue
        return False

    try:
        _check(url)
        opener = build_opener(_KnownHosts, HTTPSHandler(context=_context()))
        opener.addheaders = [("User-Agent", "Natterpad")]  # or Python would send its version
        with opener.open(url, timeout=_STALLED_SECONDS) as response:
            while (chunk := response.read1(_CHUNK)) and pass_on(chunk):
                pass
        pass_on(b"")
    except HTTPError as err:
        err.close()
        pass_on(Missing("GitHub doesn't have that file.") if err.code == 404
                else Unreachable(f"GitHub answered with error {err.code}."))
    except (OSError, HTTPException):
        pass_on(Unreachable("GitHub could not be reached."))
    except Exception as err:
        pass_on(err)


def fetch_small(url: str, largest: int) -> bytes:
    data = b""
    for chunk in _chunks(url, _SMALL_FILE_SECONDS):
        data += chunk
        if len(data) > largest:
            raise UpdateError("The update's description is too large, so it was refused.")
    return data


def save(installer: Installer, file: BinaryIO, between: Callable[[], None]) -> None:
    """Write it to an open file. It must still be verified. between is called after each piece, and may wait."""
    count = 0
    for chunk in _chunks(installer.url, _INSTALLER_SECONDS):
        count += len(chunk)
        if count > installer.size:
            raise UpdateError("The download is larger than the file that was signed, so it was refused.")
        file.write(chunk)
        between()
    file.flush()
    if count < installer.size:
        raise Unreachable("The download stopped early. Try again.")


def verify(installer: Installer, file: BinaryIO) -> None:
    """Check what is in the open file now, which is the file that must then be used."""
    file.seek(0, 2)
    size = file.tell()
    file.seek(0)
    if size != installer.size or hashlib.file_digest(file, "sha256").hexdigest() != installer.sha256:
        raise UpdateError("The download isn't the file that was signed, so it was refused.")
    file.seek(0)
