"""Goes through the installer's pages as a person would, in light and dark, and photographs each one.

For CI only: it installs Natterpad, removes it again, and changes the current user's theme.
Run from the repository root: uv run python packaging/check_wizard.py INSTALLER SCREENSHOTS
"""
import ctypes
import os
import subprocess
import sys
import time
import winreg
from ctypes import wintypes
from pathlib import Path

from PIL import ImageGrab

user32 = ctypes.WinDLL("user32")
user32.SendMessageTimeoutW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPVOID, wintypes.UINT,
                                       wintypes.UINT, ctypes.POINTER(ctypes.c_size_t))
user32.PostMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
user32.SetForegroundWindow.argtypes = (wintypes.HWND,)
user32.IsWindowVisible.argtypes = (wintypes.HWND,)
dwmapi = ctypes.WinDLL("dwmapi")
dwmapi.DwmGetWindowAttribute.argtypes = (wintypes.HWND, wintypes.DWORD, ctypes.POINTER(wintypes.RECT), wintypes.DWORD)
_LOOK = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = (_LOOK, wintypes.LPARAM)
user32.EnumChildWindows.argtypes = (wintypes.HWND, _LOOK, wintypes.LPARAM)

_GET_TEXT, _CLICK, _ABORT_IF_HUNG = 0x0D, 0xF5, 2
_VISIBLE_EDGES = 9
_THEMES = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
_APP = Path(os.environ["LOCALAPPDATA"], "Programs", "Natterpad")
_PAGES = (("welcome", "Talk instead of typing", "Next"), ("choices", "no NVIDIA GPU found", "Install"),
          ("finished", "Natterpad is installed", None))


def text_of(window: int) -> str:
    text = ctypes.create_unicode_buffer(1024)
    user32.SendMessageTimeoutW(window, _GET_TEXT, len(text), text, _ABORT_IF_HUNG, 2000, None)
    return text.value


def windows(parent: int | None = None) -> dict[int, str]:
    """The visible windows, or the visible parts of one, with their texts."""
    found = []

    @_LOOK
    def look(window: int, _argument: int) -> bool:
        if user32.IsWindowVisible(window):
            found.append(window)
        return True

    if parent:
        user32.EnumChildWindows(parent, look, 0)
    else:
        user32.EnumWindows(look, 0)
    return {window: text_of(window) for window in found}


def wait_for_page(text: str, seconds: float = 180) -> tuple[int, dict[int, str]]:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        for window, title in windows().items():
            if title == "Natterpad Setup":
                parts = windows(window)
                if any(text in part for part in parts.values()):
                    return window, parts
        time.sleep(0.3)
    sys.exit(f"FAILED: no page says {text!r}")


def click(window: int, button: int, text: str) -> None:
    """Again if the page that says text is still there, as a click can get lost."""
    for _attempt in range(5):
        user32.PostMessageW(button, _CLICK, 0, 0)
        time.sleep(3)
        if not any(text in part for part in windows(window).values()):
            return
    sys.exit(f"FAILED: the page that says {text!r} did not go away")


def photograph(window: int, path: Path) -> None:
    user32.SetForegroundWindow(window)
    time.sleep(1)
    place = wintypes.RECT()
    if dwmapi.DwmGetWindowAttribute(window, _VISIBLE_EDGES, ctypes.byref(place), ctypes.sizeof(place)):
        sys.exit("FAILED: Windows did not say where the installer is")
    ImageGrab.grab((place.left, place.top, place.right, place.bottom)).save(path)


def go_through(installer: Path, folder: Path, theme: str) -> None:
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _THEMES) as key:
        winreg.SetValueEx(key, "AppsUseLightTheme", 0, winreg.REG_DWORD, theme == "light")
    subprocess.Popen([installer, "/CURRENTUSER"])
    for name, text, button in _PAGES:
        window, parts = wait_for_page(text)
        photograph(window, folder / f"{theme}-{name}.png")
        print(f"ok: the {name} page in {theme}", flush=True)
        if button:
            choices = [part for part, label in parts.items() if label.replace("&", "") == button]
            if len(choices) != 1:
                sys.exit(f"FAILED: the {name} page has no {button} button: {sorted(parts.values())}")
            click(window, choices[0], text)
    # Without choosing Finish, which would start Natterpad and its download.
    subprocess.run(["taskkill", "/f", "/t", "/im", installer.name], check=True, capture_output=True)
    subprocess.run(["taskkill", "/f", "/im", f"{installer.stem}.tmp"], capture_output=True)


if __name__ == "__main__":
    setup, screenshots = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
    screenshots.mkdir(exist_ok=True)
    for shade in ("light", "dark"):
        go_through(setup, screenshots, shade)
    subprocess.run([_APP / "unins000.exe", "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], check=True)
