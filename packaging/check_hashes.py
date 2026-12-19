"""Stops unless a folder holds exactly the installers that the build jobs made, by their SHA-256.

The jobs' outputs are in BUILT, as pairs of a checksum and a file name.
Run from the repository root: PYTHONPATH=. python packaging/check_hashes.py FOLDER
"""
import hashlib
import os
import sys
from pathlib import Path

from natterpad.updates.manifest import INSTALLERS
from natterpad.version import VERSION


def main(folder: Path) -> None:
    words = os.environ["BUILT"].split()
    built = dict(zip(words[1::2], words[::2], strict=True))
    found = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in folder.iterdir()}
    wanted = {name.format(VERSION) for name in INSTALLERS.values()}
    if found != built or found.keys() != wanted:
        sys.exit(f"These aren't the files that were built.\nFound: {found}\nBuilt: {built}")
    print("\n".join(f"{checksum}  {name}" for name, checksum in found.items()))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
