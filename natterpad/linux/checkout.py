"""The git folder that Natterpad runs from: what state it is in, and moving it to a release and back."""
import os
import subprocess
from pathlib import Path

from ..updates.errors import UpdateError
from ..updates.manifest import Release
from ..updates.trust import REPOSITORY
from ..version import parse

_SOURCE = f"{REPOSITORY}.git"
_FETCHED = "refs/natterpad/release"
_PREVIOUS = "refs/natterpad/previous"  # exists only while an update is under way
_OPTIONS = (
    "core.hooksPath=/dev/null",  # the user's hooks are for their own work
    "protocol.allow=never", "protocol.https.allow=always",
    f"url.{_SOURCE}.insteadOf={_SOURCE}",  # beats a shorter rule of the user's, such as one for SSH
    "fetch.fsckObjects=true",
)
_ELSEWHERE = {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"}  # would point git at another folder


class Checkout:
    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def check(self) -> None:
        """Refuse anything that an update could lose or that isn't a plain copy of a release or of main."""
        if not (self._folder / ".git").exists():
            raise UpdateError("This folder isn't a git checkout, so it can't be updated. "
                              "Follow the README's steps to install it again.")
        if self._git("status", "--porcelain", "--untracked-files=no"):
            raise UpdateError("This folder has changes of its own. Commit or undo them, then try again. "
                              f"To see them: git -C {self._folder} status")
        if self._branch() != "main" and not self._on_release():
            raise UpdateError("This folder isn't on main or on a release, so it was left alone.")

    def fetch(self, release: Release) -> None:
        """Get the release's tag, and make sure that it is the commit that was signed."""
        self._git("fetch", "--quiet", "--no-tags", _SOURCE, f"+refs/tags/v{release.version}:{_FETCHED}")
        if self._commit(_FETCHED) != release.commit:
            raise UpdateError("The release's tag isn't the commit that was signed, so it was refused.")
        if not self._succeeds("merge-base", "--is-ancestor", "HEAD", release.commit):
            raise UpdateError("This folder has commits that the release doesn't, so it was left alone.")

    def move_to(self, release: Release) -> None:
        """git itself stops if a file that it doesn't know would be overwritten."""
        self._git("update-ref", _PREVIOUS, "HEAD")
        if self._branch():
            self._git("merge", "--quiet", "--ff-only", "--no-overwrite-ignore", release.commit)
        else:
            self._git("checkout", "--quiet", "--detach", "--no-overwrite-ignore", release.commit)
            self._keep_tag(f"refs/tags/v{release.version}", release.commit)

    def changed(self, *paths: str) -> bool:
        """Whether the update changed any of these."""
        return not self._succeeds("diff", "--quiet", _PREVIOUS, "HEAD", "--", *paths)

    def unfinished(self) -> bool:
        return self._succeeds("rev-parse", "--quiet", "--verify", _PREVIOUS)

    def go_back(self) -> None:
        """Leave a folder alone that has been worked in since the update was cut short."""
        if self._commit("HEAD") not in (self._commit(_PREVIOUS), self._commit(_FETCHED)):
            raise UpdateError("this folder has new commits since the update was interrupted. To keep them and go on: "
                              f"git -C {self._folder} update-ref -d {_PREVIOUS}")
        self._git("reset", "--quiet", "--keep", _PREVIOUS)

    def finish(self) -> None:
        self._git("update-ref", "-d", _PREVIOUS)

    def _keep_tag(self, tag: str, commit: str) -> None:
        """The tag is how the next update knows that this is a release."""
        if not self._succeeds("rev-parse", "--quiet", "--verify", tag):
            self._git("update-ref", tag, commit)

    def _branch(self) -> str:
        """Empty when no branch is checked out."""
        return self._run("symbolic-ref", "--quiet", "--short", "HEAD").stdout.strip()

    def _on_release(self) -> bool:
        if self._branch():
            return False
        for tag in self._git("tag", "--points-at", "HEAD").split():
            try:
                parse(tag.removeprefix("v"))
                return True
            except ValueError:
                continue
        return False

    def _commit(self, name: str) -> str:
        return self._git("rev-parse", "--verify", f"{name}^{{commit}}").strip()

    def _succeeds(self, *arguments: str) -> bool:
        return self._run(*arguments).returncode == 0

    def _git(self, *arguments: str) -> str:
        result = self._run(*arguments)
        if result.returncode:
            raise UpdateError(f"git {arguments[0]} failed: {result.stderr.strip()}")
        return result.stdout

    def _run(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        options = [part for option in _OPTIONS for part in ("-c", option)]
        environment = {name: value for name, value in os.environ.items() if name not in _ELSEWHERE}
        try:
            return subprocess.run(["git", "-C", str(self._folder), *options, *arguments], capture_output=True,
                                  text=True, stdin=subprocess.DEVNULL, env={**environment, "GIT_TERMINAL_PROMPT": "0"})
        except FileNotFoundError:
            raise UpdateError("git isn't installed.") from None
