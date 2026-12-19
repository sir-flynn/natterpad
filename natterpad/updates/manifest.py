"""The signed description of a release: its version, its commit, and the installers' sizes and checksums.

The file is one line with the signature, then the JSON that it signs. Both arrive together, so
they always belong to each other. Nothing in the JSON is looked at until the signature is checked.
"""
import json
import re
from typing import NamedTuple

from nacl.exceptions import BadSignatureError
from nacl.signing import SigningKey, VerifyKey

from ..version import Version, parse
from . import trust
from .errors import UpdateError

FILE_NAME = "natterpad-release.txt"
LARGEST_MANIFEST = 16_384
# Copies that are already installed look for these names, so they must stay the same.
INSTALLERS = {
    "windows": "Natterpad-Setup-{}.exe",
    "mac": "Natterpad-{}-Apple-silicon.tar.xz",
    "mac-first-install": "Natterpad-{}-Apple-silicon.dmg",  # signed too, though the app never downloads it
}

_PURPOSE = b"natterpad release 1\n"  # signed too, so a signature made for anything else is no use here
_LARGEST_INSTALLER = 1_000_000_000
_SIGNATURE = re.compile(rb"[0-9a-f]{128}")
_SHA1 = re.compile(r"[0-9a-f]{40}")
_SHA256 = re.compile(r"[0-9a-f]{64}")


class Installer(NamedTuple):
    url: str
    size: int
    sha256: str


class Release(NamedTuple):
    version: Version
    commit: str
    installers: dict[str, Installer]


def notes_url(version: Version) -> str:
    return f"{trust.REPOSITORY}/releases/tag/v{version}"


def sign(payload: bytes, key: SigningKey) -> bytes:
    return key.sign(_PURPOSE + payload).signature.hex().encode() + b"\n" + payload


def read(data: bytes) -> Release:
    """Raises UpdateError unless one of the keys in this copy signed exactly this."""
    if not trust.PUBLIC_KEYS:
        raise UpdateError("This copy of Natterpad has no key to check updates with, so it can't update itself. "
                          f"To update by hand, see {trust.REPOSITORY}#updates")
    signature, _, payload = data.partition(b"\n")
    if not _SIGNATURE.fullmatch(signature) or not any(_signed(payload, signature, key) for key in trust.PUBLIC_KEYS):
        raise UpdateError("The update isn't signed by Natterpad's key, so it was refused.")
    try:
        return _release(json.loads(payload))
    except (ValueError, TypeError, KeyError, RecursionError):
        raise UpdateError("The update's description is damaged, so it was refused.") from None


def _signed(payload: bytes, signature: bytes, key: str) -> bool:
    try:
        VerifyKey(bytes.fromhex(key)).verify(_PURPOSE + payload, bytes.fromhex(signature.decode()))
        return True
    except BadSignatureError:
        return False


def _release(data: dict) -> Release:
    version = parse(data["version"])
    installers = {}
    for system, name in INSTALLERS.items():
        entry = data["installers"][system]
        size = entry["size"]
        if type(size) is not int or not 0 < size <= _LARGEST_INSTALLER:
            raise ValueError("size")
        url = f"{trust.REPOSITORY}/releases/download/v{version}/{name.format(version)}"
        installers[system] = Installer(url, size, _matching(_SHA256, entry["sha256"]))
    return Release(version, _matching(_SHA1, data["commit"]), installers)


def _matching(form: re.Pattern, text: str) -> str:
    if not form.fullmatch(text):
        raise ValueError("checksum")
    return text
