"""Updates an installed Natterpad from its own menu, as a person would, after refusing a changed installer.

For CI only: it installs Natterpad for the current user. FOLDER/www is served on https://localhost:8443 meanwhile.
Run from the repository root: uv run python packaging/check_windows_update.py OLD_INSTALLER FOLDER OLD NEW
"""
import ctypes
import json
import os
import subprocess
import sys
import time
import winreg
from collections.abc import Callable
from ctypes import wintypes
from pathlib import Path

user32 = ctypes.WinDLL("user32")
for function, arguments in ((user32.PostMessageW, (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)),
                            (user32.SendMessageW, (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)),
                            (user32.GetMenuItemCount, (wintypes.HMENU,)),
                            (user32.GetMenuStringW, (wintypes.HMENU, wintypes.UINT, wintypes.LPWSTR, ctypes.c_int,
                                                     wintypes.UINT)),
                            (user32.FindWindowW, (wintypes.LPCWSTR, wintypes.LPCWSTR))):
    function.argtypes = arguments
user32.FindWindowW.restype = wintypes.HWND
user32.SendMessageW.restype = ctypes.c_void_p

APP = Path(os.environ["LOCALAPPDATA"], "Programs", "Natterpad")
DATA = Path(os.environ["LOCALAPPDATA"], "Natterpad")
USER = Path(os.environ["APPDATA"], "Natterpad")
LOG = DATA / "logs/natterpad.log"
STATS = '{"days": {"2026-12-19": {"phrases": 1, "typed": 1234}}, "hours": [1234' + ", 0" * 23 + "]}"
_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
_TRAY_MESSAGE, _RIGHT_CLICK, _GET_MENU, _CHARACTER = 0x40B, 0x205, 0x1E1, 0x102
_BY_POSITION = 0x400


def check(passed: object, what: str) -> None:
    if not passed:
        print(LOG.read_text() if LOG.exists() else "there is no log")
        sys.exit(f"FAILED: {what}")
    print("ok:", what, flush=True)


def wait_until(happened: Callable[[], object], seconds: float = 60) -> bool:
    deadline = time.monotonic() + seconds
    while not happened():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.5)
    return True


def logged(text: str, times: int = 1) -> bool:
    return LOG.exists() and LOG.read_text().count(text) >= times


def command(*arguments: str) -> str:
    result = subprocess.run([APP / "NatterpadCommand.exe", *arguments], capture_output=True, text=True)
    return f"{result.stdout}{result.stderr}".strip()


def version() -> str | None:
    """None while the files are being replaced."""
    try:
        return command("--version")
    except OSError:
        return None


def running() -> int:
    listed = subprocess.run(["tasklist", "/fi", "imagename eq Natterpad.exe", "/fo", "csv", "/nh"],
                            capture_output=True, text=True).stdout
    return listed.count('"Natterpad.exe"')


def startup() -> str:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN) as key:
        return winreg.QueryValueEx(key, "Natterpad")[0]


def tray_windows() -> list[int]:
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def look(window: int, _argument: int) -> bool:
        name = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(wintypes.HWND(window), name, 256)
        if name.value.startswith("Natterpad") and name.value.endswith("SystemTrayIcon"):
            found.append(window)
        return True

    user32.EnumWindows(look, 0)
    return found


def choose(letter: str) -> list[str]:
    """Open the tray icon's menu and press the first letter of an item. Returns the names of every item."""
    for window in tray_windows():
        user32.PostMessageW(window, _TRAY_MESSAGE, 0, _RIGHT_CLICK)
    check(wait_until(lambda: user32.FindWindowW("#32768", None), 20), "the menu opens")
    time.sleep(1)
    popup = user32.FindWindowW("#32768", None)
    menu = user32.SendMessageW(popup, _GET_MENU, 0, 0)
    names = []
    for index in range(user32.GetMenuItemCount(menu)):
        name = ctypes.create_unicode_buffer(256)
        user32.GetMenuStringW(menu, index, name, 256, _BY_POSITION)
        names.append(name.value)
    print("menu:", names, flush=True)
    user32.PostMessageW(popup, _CHARACTER, ord(letter), 0)
    return names


def main(installer: Path, folder: Path, old: str, new: str) -> None:
    subprocess.run([installer, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], check=True)
    check(version() == old, f"{old} is installed")
    USER.mkdir(parents=True, exist_ok=True)
    (USER / "stats.json").write_text(STATS)
    command("settings", "set", "talk-key", "F15")
    command("names", "add", "Natterjack")
    kept = {path.name: path.read_bytes() for path in USER.iterdir()}
    at_startup = startup()
    subprocess.Popen([APP / "Natterpad.exe"])
    check(wait_until(lambda: logged("dictation ready"), 300), "it becomes ready")
    models = sorted((DATA / "models").rglob("*"))

    told = USER / "updates.json"
    check(wait_until(lambda: told.exists() and json.loads(told.read_text())["told"] == new, 240),
          "it finds the new version by itself")
    check(f"Natterpad {new} is available" in command("update"), "the command says so too")

    download = folder / f"www/releases/download/v{new}/Natterpad-Setup-{new}.exe"
    good = download.read_bytes()
    download.write_bytes(good[:-1] + bytes([good[-1] ^ 1]))
    names = choose("u")
    check(f"Update to {new}" in names and f"What's new in {new}" in names, "the menu offers it")
    check(wait_until(lambda: logged("isn't the file that was signed"), 180), "a changed installer is refused")
    check(version() == old and running(), "the old version goes on")
    download.write_bytes(good)

    with (APP / "bin/natterpad.cmd").open("rb"):  # it is replaced after everything else, which fails while it is open
        failed = subprocess.run([download, "/SILENT", "/NOCANCEL", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER",
                                 "/RELAUNCH=yes"]).returncode
    check(failed, f"an install that fails halfway says so, with code {failed}")
    check(version() == old, "the old version is put back")
    check(wait_until(lambda: logged("dictation ready", 2), 300), "it starts again")
    check(not (APP / "previous").exists() and running() == 1, "nothing is left over")

    choose("u")
    check(wait_until(lambda: version() == new, 300), f"{new} is installed from the menu")
    check(wait_until(lambda: logged("dictation ready", 3), 300), "it starts again by itself and becomes ready")
    check(running() == 1, "one copy is running")
    check(not (APP / "previous").exists() and not (APP / "replaced").exists(), "the old version is deleted")
    for name, data in kept.items():
        check((USER / name).read_bytes() == data, f"{name} is kept")
    check(sorted((DATA / "models").rglob("*")) == models, "the speech model is kept")
    check(startup() == at_startup, "it still starts at sign-in")
    check(wait_until(lambda: not (DATA / "updates").exists(), 90), "the download is deleted")
    log = LOG.read_text()
    print(log)
    check("Traceback" not in log and os.environ["USERNAME"] not in log, "the log has no errors or personal paths")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), *sys.argv[3:])
