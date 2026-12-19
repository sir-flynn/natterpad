"""Describes the installers in a folder and signs the description with the key in NATTERPAD_SIGNING_KEY.

Run from the repository root: PYTHONPATH=. python packaging/sign_release.py FOLDER COMMIT
"""
import hashlib
import json
import os
import sys
from pathlib import Path

from nacl.signing import SigningKey

from natterpad.updates.errors import UpdateError
from natterpad.updates.manifest import FILE_NAME, INSTALLERS, LARGEST_MANIFEST, read, sign
from natterpad.version import VERSION


def describe(installer: Path) -> dict:
    with installer.open("rb") as file:
        return {"size": installer.stat().st_size, "sha256": hashlib.file_digest(file, "sha256").hexdigest()}


def main(folder: Path, commit: str) -> None:
    secret = os.environ.get("NATTERPAD_SIGNING_KEY", "").strip()
    if not secret:
        sys.exit("The secret NATTERPAD_SIGNING_KEY isn't set, so nothing can be released. See RELEASING.md")
    installers = {system: describe(folder / name.format(VERSION)) for system, name in INSTALLERS.items()}
    payload = json.dumps({"version": VERSION, "commit": commit, "installers": installers}, indent=2).encode()
    data = sign(payload, SigningKey(bytes.fromhex(secret)))
    try:
        read(data)  # as the app does, so the key has to be one that this version accepts
    except UpdateError as err:
        sys.exit(f"The app would refuse this release: {err}")
    if len(data) > LARGEST_MANIFEST:
        sys.exit("The description is too large for the app.")
    (folder / FILE_NAME).write_bytes(data)
    print(payload.decode())


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2])
