"""Makes a release that only this computer offers, to test updating. For CI only: it changes the source files.

Run from the repository root with PYTHONPATH=. and one of:
  practice_release.py prepare FOLDER    make a throwaway key, and a build that trusts it and https://localhost:8443
  practice_release.py version X.Y.Z     change the version everywhere
  practice_release.py publish FOLDER    sign what is in dist, and put it where a server for FOLDER/www finds it
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from nacl.signing import SigningKey

from natterpad.updates.manifest import FILE_NAME, INSTALLERS
from natterpad.version import VERSION
from tests.fake_github import make_certificate

_ADDRESS = "localhost:8443"


def prepare(folder: Path) -> None:
    folder.mkdir(parents=True)
    key = SigningKey.generate()
    (folder / "signing-key").write_text(key.encode().hex())
    make_certificate(folder / "certificate.pem")
    Path("natterpad/updates/trust.py").write_text(
        f'REPOSITORY = "https://{_ADDRESS}"\nHOSTS = frozenset({{"{_ADDRESS}"}})\n'
        f'PUBLIC_KEYS = ("{key.verify_key.encode().hex()}",)\n')


def set_version(version: str) -> None:
    for name, before in (("natterpad/version.py", "VERSION = "), ("pyproject.toml", '\nname = "natterpad"\nversion = '),
                         ("uv.lock", '\nname = "natterpad"\nversion = ')):
        path = Path(name)
        text, count = re.subn(re.escape(f'{before}"{VERSION}"'), lambda _match: f'{before}"{version}"',
                              path.read_text(encoding="utf-8"))
        if count != 1:
            sys.exit(f"{name} has {count} places for the version")
        path.write_text(text, encoding="utf-8", newline="\n")


def publish(folder: Path) -> None:
    files = [Path("dist", name.format(VERSION)) for name in INSTALLERS.values()]
    for file in files:
        if not file.exists():
            file.write_bytes(b"built on another system")
    commit = subprocess.run(["git", "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
    subprocess.run([sys.executable, "packaging/sign_release.py", "dist", commit], check=True,
                   env={**os.environ, "NATTERPAD_SIGNING_KEY": (folder / "signing-key").read_text()})
    latest, downloads = folder / "www/releases/latest/download", folder / f"www/releases/download/v{VERSION}"
    for place, names in ((latest, [Path("dist", FILE_NAME)]), (downloads, files)):
        place.mkdir(parents=True)
        for name in names:
            shutil.copy(name, place)


if __name__ == "__main__":
    action, argument = sys.argv[1:]
    if action == "version":
        set_version(argument)
    else:
        {"prepare": prepare, "publish": publish}[action](Path(argument))
