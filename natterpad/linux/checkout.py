"""The git folder that Natterpad runs from: what state it is in, and moving it to a release and back."""
import json
import os
import time
from pathlib import Path
from typing import NamedTuple

from ..updates.errors import UpdateError
from ..version import parse
from .git import Git

_RELEASE = "refs/natterpad/release"
_PREVIOUS = "refs/natterpad/previous"  # exists only while an update is under way; run.sh looks for it too
_LOCK_SECONDS = 5.0


class Progress(NamedTuple):
    """What has to be known to undo an update, even after a power cut."""
    version: str  # the one before
    running: bool  # whether the service has to run again
    install: bool = False  # whether install.sh has to run again


class Checkout:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self._git = Git(folder)

    def check(self) -> None:
        """Refuse anything that an update could lose or that isn't a plain copy of a release or of main."""
        if not (self.folder / ".git").exists():
            raise UpdateError("This folder isn't a git checkout, so it can't be updated. "
                              "Follow the README's steps to install it again.")
        if self._git("status", "--porcelain", "--untracked-files=no"):
            raise UpdateError("This folder has changes of its own. Commit or undo them, then try again. "
                              f"To see them: git -C {self.folder} status")
        if self._branch() != "main" and not self._on_release():
            raise UpdateError("This folder isn't on main or on a release, so it was left alone.")

    def fetch(self, commit: str) -> None:
        """Get exactly the commit that was signed, whatever the release's tag says."""
        self._git.download(commit, _RELEASE)
        if not self._git.succeeds("merge-base", "--is-ancestor", "HEAD", commit):
            raise UpdateError("This folder has commits that the release doesn't, so it was left alone.")
        new = self._git("diff", "--name-only", "--no-renames", "--diff-filter=A", "-z", "HEAD", _RELEASE)
        if in_the_way := [path for path in new.split("\0") if path and os.path.lexists(self.folder / path)]:
            raise UpdateError("The release has files with the same names as yours, so move yours elsewhere: "
                              + " ".join(in_the_way))

    def changes(self, *paths: str) -> bool:
        """Whether the fetched release changes any of these."""
        return not self._git.succeeds("diff", "--quiet", "HEAD", _RELEASE, "--", *paths)

    def begin(self, progress: Progress) -> None:
        self.note(progress)
        self._git("update-ref", _PREVIOUS, "HEAD")

    def note(self, progress: Progress) -> None:
        """Whole or not at all, even if the power goes."""
        path = self._notes()
        new = path.with_suffix(".new")
        try:
            with new.open("w") as file:
                file.write(json.dumps(progress._asdict()) + "\n")
                file.flush()
                os.fsync(file.fileno())
            new.replace(path)
            folder = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(folder)  # the new name too
            finally:
                os.close(folder)
        except OSError as err:
            raise UpdateError(f"The update's notes could not be written: {err.strerror}") from None

    def progress(self) -> Progress | None:
        """None if the notes are missing or damaged."""
        try:
            return Progress(**json.loads(self._notes().read_text()))
        except (OSError, ValueError, TypeError):
            return None

    def unfinished(self) -> bool:
        return self._git.succeeds("rev-parse", "--quiet", "--verify", _PREVIOUS)

    def finish(self) -> None:
        os.sync()  # every file has to be on the disk before what could restore it is forgotten
        self._git("update-ref", "-d", _PREVIOUS)
        self._notes().unlink(missing_ok=True)

    def move_to(self, version: str, commit: str) -> None:
        """git itself stops if a file that it doesn't know would be overwritten."""
        if self._branch():
            self._git("merge", "--quiet", "--ff-only", "--no-overwrite-ignore", commit)
        else:
            self._git("checkout", "--quiet", "--detach", "--no-overwrite-ignore", commit)
            self._keep_tag(f"refs/tags/v{version}", commit)

    def restore(self) -> None:
        """Put the previous version back, even if git was stopped halfway. Leaves the user's own files alone."""
        if self._commit("HEAD") not in (self._commit(_PREVIOUS), self._commit(_RELEASE)):
            raise UpdateError("This folder has new commits since the update was interrupted. To keep them and go on: "
                              f"git -C {self.folder} update-ref -d {_PREVIOUS}")
        self._remove_lock()
        listed = self._git("diff", "--name-only", "--no-renames", "-z", _PREVIOUS, _RELEASE)
        old = {path: self._git.content(_PREVIOUS, path) for path in listed.split("\0") if path}
        theirs = [path for path, before in old.items() if not self._is_ours(path, before)]
        if theirs:
            raise UpdateError("These files were changed since the update began, so move them elsewhere: "
                              + " ".join(theirs))
        self._git("reset", "--quiet", _PREVIOUS)  # leaves the files themselves alone
        if kept := [path for path, before in old.items() if before is not None]:
            self._git("checkout", "--quiet", _PREVIOUS, "--", *kept)
        for path in old.keys() - set(kept):
            (self.folder / path).unlink(missing_ok=True)
        if not self._git.succeeds("diff", "--quiet", _PREVIOUS, "--", *old):
            raise UpdateError("Some files of the old version could not be put back.")

    def _is_ours(self, path: str, before: bytes | None) -> bool:
        """The file of either version, a missing one, or one that git had only begun to write."""
        try:
            now = (self.folder / path).read_bytes()
        except (FileNotFoundError, NotADirectoryError):
            return True
        new = self._git.content(_RELEASE, path)
        return now == before or (new is not None and new.startswith(now))

    def _remove_lock(self) -> None:
        """git leaves this behind when the power goes. A git that is still at work removes it within moments."""
        lock = self.folder / self._git("rev-parse", "--git-path", "index.lock").strip()
        deadline = time.monotonic() + _LOCK_SECONDS
        while lock.exists() and time.monotonic() < deadline:
            time.sleep(0.1)
        lock.unlink(missing_ok=True)

    def _notes(self) -> Path:
        return self.folder / self._git("rev-parse", "--git-path", "natterpad-update.json").strip()

    def _keep_tag(self, tag: str, commit: str) -> None:
        """The tag is how the next update knows that this is a release."""
        if not self._git.succeeds("rev-parse", "--quiet", "--verify", tag):
            self._git("update-ref", tag, commit)

    def _branch(self) -> str:
        """Empty when no branch is checked out."""
        if not self._git.succeeds("symbolic-ref", "--quiet", "HEAD"):
            return ""
        return self._git("symbolic-ref", "--short", "HEAD").strip()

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
