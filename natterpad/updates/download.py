"""Downloads from GitHub: HTTPS only, from known hosts, with limits on size and time."""
import hashlib
import ssl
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
    _check(url)
    opener = build_opener(_KnownHosts, HTTPSHandler(context=_context()))
    opener.addheaders = [("User-Agent", "Natterpad")]  # or Python would send its version
    deadline = time.monotonic() + seconds
    try:
        with opener.open(url, timeout=_STALLED_SECONDS) as response:
            while chunk := response.read1(_CHUNK):
                yield chunk
                if time.monotonic() > deadline:
                    raise Unreachable("The download took too long.")
    except HTTPError as err:
        err.close()
        if err.code == 404:
            raise Missing("GitHub doesn't have that file.") from None
        raise Unreachable(f"GitHub answered with error {err.code}.") from None
    except (OSError, HTTPException) as err:
        raise Unreachable("GitHub could not be reached.") from err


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
