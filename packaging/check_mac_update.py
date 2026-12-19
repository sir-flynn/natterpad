"""Updates an installed Natterpad from its own menu, as a person would, after refusing a changed download.

For CI only, like check_mac_app.py, whose helpers it uses. FOLDER/www is served on https://localhost:8443 meanwhile.
Run from the repository root with PYTHONPATH=.
uv run python packaging/check_mac_update.py OLD_DMG FOLDER OLD NEW SCREENSHOTS
"""
import json
import re
import subprocess
import sys
from pathlib import Path

import check_mac_app as mac
from check_mac_app import (
    APP, COMMAND, DATA, LOG, allow_microphone, check, choose, logged, permission, run, running, screenshot, wait_until,
)
from tests.mac_desktop import pump

STATS = '{"days": {"2026-12-19": {"phrases": 1, "typed": 1234}}, "hours": [1234' + ", 0" * 23 + "]}"


def allow(times: int) -> None:
    """Allow this build and no other, as a person does for an app without an Apple signature."""
    check(wait_until(lambda: logged("waiting for the Microphone permission", times)), "it asks for the microphone")
    pump(3)
    screenshot(f"asks-for-microphone-{times}")
    allow_microphone()
    check(wait_until(lambda: logged("waiting for the Accessibility permission", times)), "it asks to control the Mac")
    requirement = re.search(r"designated => (.+)", run("codesign", "-d", "-r-", APP))[1]
    compiled = Path("/tmp/natterpad-requirement")
    subprocess.run(["csreq", "-r-", "-b", compiled], input=requirement, text=True, check=True)
    print("allowing", requirement)
    permission("Accessibility", f"X'{compiled.read_bytes().hex()}'")
    check(wait_until(lambda: logged("dictation ready", times), 180), "it becomes ready")


def main(image: Path, folder: Path, old: str, new: str) -> None:
    mac.install(image)
    check(run(COMMAND, "--version") == old, f"{old} is installed")
    DATA.mkdir(parents=True, exist_ok=True)
    (DATA / "stats.json").write_text(STATS)
    run(COMMAND, "settings", "set", "talk-key", "F15")
    run(COMMAND, "names", "add", "Natterjack")
    run(COMMAND, "settings", "set", "updates", "off")
    run("open", APP)
    allow(1)
    models = sorted((DATA / "models").rglob("*"))

    names = choose("Check for Updates")
    check("Check for Updates" in names, "the menu offers to check while that is turned off")
    check(wait_until(lambda: logged(f"{new} is available"), 60), "it finds the new version when asked")
    told = DATA / "updates.json"
    check(not told.exists(), "it didn't look by itself")
    run(COMMAND, "settings", "set", "updates", "on")
    kept = {name: (DATA / name).read_bytes() for name in ("stats.json", "settings.json", "names.txt")}
    check(wait_until(lambda: told.exists() and json.loads(told.read_text())["told"] == new, 240),
          "it finds the new version by itself")
    screenshot("told-about-update")
    check(f"Natterpad {new} is available" in run(COMMAND, "update"), "the command says so too")

    download = folder / f"www/releases/download/v{new}/Natterpad-{new}-Apple-silicon.tar.xz"
    good = download.read_bytes()
    download.write_bytes(good[:-1] + bytes([good[-1] ^ 1]))
    names = choose(f"Update to {new}")
    check(f"Update to {new}" in names and f"What's New in {new}" in names, "the menu offers it")
    check(wait_until(lambda: logged("isn't the file that was signed"), 120), "a changed download is refused")
    check(run(COMMAND, "--version") == old and running(), "the old version goes on")
    download.write_bytes(good)

    choose(f"Update to {new}")
    check(wait_until(lambda: run(COMMAND, "--version") == new, 180), f"{new} is installed from the menu")
    allow(2)  # it starts again by itself, and macOS wants the permissions again
    check(run("codesign", "--verify", "--deep", "--strict", APP) == "", "the signature is intact")
    check(not list(APP.parent.glob(".natterpad-update-*")), "nothing is left behind")
    for name, data in kept.items():
        check((DATA / name).read_bytes() == data, f"{name} is kept")
    check(sorted((DATA / "models").rglob("*")) == models, "the speech model is kept")
    log = LOG.read_text()
    print(log)
    check("Traceback" not in log and Path.home().name not in log, "the log has no errors or personal paths")


if __name__ == "__main__":
    mac.SCREENSHOTS = Path(sys.argv[5])
    mac.SCREENSHOTS.mkdir(exist_ok=True)
    mac.IDENTIFIER = "io.github.sir-flynn.natterpad"
    main(Path(sys.argv[1]), Path(sys.argv[2]), *sys.argv[3:5])
