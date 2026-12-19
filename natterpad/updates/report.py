"""`natterpad update` on Windows and Mac, where the app itself installs updates."""
from ..version import VERSION
from .manifest import notes_url
from .releases import find_newer


def update() -> None:
    release = find_newer()
    if release is None:
        print(f"Natterpad {VERSION} is the newest version.")
        return
    print(f"Natterpad {release.version} is available. What's new: {notes_url(release.version)}\n"
          f"To install it, click Natterpad's icon and choose Update to {release.version}. "
          "If it isn't there, choose Check for updates first.")
