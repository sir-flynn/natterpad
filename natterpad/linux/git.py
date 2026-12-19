"""Runs git in Natterpad's folder, out of reach of the user's hooks, Ctrl+C and endless downloads."""
import contextlib
import os
import resource
import signal
import subprocess
from pathlib import Path

from ..updates import trust
from ..updates.errors import UpdateError

SOURCE = f"{trust.REPOSITORY}.git"
_OPTIONS = (
    "core.hooksPath=/dev/null",  # the user's hooks are for their own work
    "protocol.allow=never", "protocol.https.allow=always",
    f"url.{SOURCE}.insteadOf={SOURCE}",  # beats a shorter rule of the user's, such as one for SSH
    "fetch.fsckObjects=true",
    "core.fsync=committed",  # branches and other names too, in case the power goes
    "http.lowSpeedLimit=1000", "http.lowSpeedTime=30",
)
_ELSEWHERE = {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"}  # would point git at another folder
_LARGEST_DOWNLOAD = 200_000_000
_DOWNLOAD_SECONDS = 600  # the low speed limit starts only once the connection is encrypted


class Git:
    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def __call__(self, *arguments: str) -> str:
        code, output, errors = self._run(arguments)
        if code:
            raise UpdateError(f"git {arguments[0]} failed: {errors.decode(errors='replace').strip()}")
        return os.fsdecode(output)

    def succeeds(self, *arguments: str) -> bool:
        return self._run(arguments)[0] == 0

    def content(self, commit: str, path: str) -> bytes | None:
        """A file as a commit would write it, or None if it isn't there."""
        code, output, _ = self._run(("cat-file", "--filters", f"{commit}:{path}"))
        return None if code else output

    def download(self, commit: str, name: str) -> None:
        """Fetch one commit, with what it needs, and give it this name."""
        code, _, errors = self._run(("fetch", "--quiet", "--no-tags", SOURCE, f"+{commit}:{name}"), download=True)
        if code:
            raise UpdateError(f"The release could not be downloaded: {errors.decode(errors='replace').strip()}")

    def _run(self, arguments: tuple[str, ...], download: bool = False) -> tuple[int, bytes, bytes]:
        options = [part for option in _OPTIONS for part in ("-c", option)]
        environment = {name: value for name, value in os.environ.items() if name not in _ELSEWHERE}
        try:
            # In a session of its own, it doesn't get the terminal's Ctrl+C.
            process = subprocess.Popen(
                ["git", "-C", str(self.folder), *options, *arguments], stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True,
                env={**environment, "GIT_TERMINAL_PROMPT": "0"}, preexec_fn=_limit_files if download else None)
        except FileNotFoundError:
            raise UpdateError("git isn't installed.") from None
        try:
            output, errors = process.communicate(timeout=_DOWNLOAD_SECONDS if download else None)
        except BaseException as err:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)  # with the programs that it started
            process.communicate()
            if isinstance(err, subprocess.TimeoutExpired):
                raise UpdateError("The download took too long.") from None
            raise
        return process.returncode, output, errors


def _limit_files() -> None:
    """git has no limit on the size of a download, so the system stops it when its file gets too large."""
    resource.setrlimit(resource.RLIMIT_FSIZE, (_LARGEST_DOWNLOAD, _LARGEST_DOWNLOAD))
