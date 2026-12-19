"""Stops a release that installed copies would refuse, before anything is built.

Run from the repository root: PYTHONPATH=. python packaging/check_release.py REPOSITORY [TAG]
Without a tag, only what doesn't depend on one is checked.
"""
import subprocess
import sys
import tomllib
from pathlib import Path

from nacl.signing import VerifyKey

from natterpad.updates import trust
from natterpad.version import CURRENT, VERSION, Version, parse


def check(passed: bool, problem: str) -> None:
    if not passed:
        sys.exit(f"Not releasing: {problem}")


def git(*arguments: str) -> str:
    return subprocess.run(["git", *arguments], check=True, capture_output=True, text=True).stdout


def released() -> list[Version]:
    versions = []
    for tag in git("tag", "--list", "v*").split():
        try:
            versions.append(parse(tag.removeprefix("v")))
        except ValueError:
            print(f"ignoring the tag {tag}")
    return versions


def check_tag(repository: str, tag: str) -> None:
    check(tag == f"v{VERSION}", f"the tag is {tag}, but the app is {VERSION}")
    check(CURRENT == max(released(), default=None), "there is already a newer version")
    check(not subprocess.run(["git", "merge-base", "--is-ancestor", "HEAD", "origin/main"]).returncode,
          "the tag isn't on main")
    check(trust.REPOSITORY == f"https://github.com/{repository}", f"the app looks for updates at {trust.REPOSITORY}")
    check(bool(trust.PUBLIC_KEYS), "there is no public key in natterpad/updates/trust.py. See RELEASING.md")


if __name__ == "__main__":
    project = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    check(project == VERSION, f"pyproject.toml has {project}, but natterpad/version.py has {VERSION}")
    for key in trust.PUBLIC_KEYS:
        VerifyKey(bytes.fromhex(key))  # raises if it isn't one
    if len(sys.argv) > 2:
        check_tag(*sys.argv[1:])
    print(f"Natterpad {VERSION} can be released.")
