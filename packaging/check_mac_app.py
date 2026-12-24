"""Installs Natterpad from its disk image and uses it as a person would, with a pretend AU05.

For CI only: it grants permissions by editing macOS's own database, which works only where
System Integrity Protection is off, and it removes the current user's Natterpad data.
Run from the repository root: PYTHONPATH=. uv run python packaging/check_mac_app.py DMG SCREENSHOTS
"""
import os
import pickle
import plistlib
import re
import shutil
import subprocess
import sys
import time
import wave
from collections.abc import Callable
from pathlib import Path

import numpy as np
import sounddevice as sd
from Foundation import NSDistributedNotificationCenter

from tests.mac_desktop import TextBoxes, click, create_au05, press, pump
from natterpad.desktop.clicks import HEIGHT, WIDTH, Page
from natterpad.desktop.pages import draw_page
from natterpad.macos.key_codes import CODES
from natterpad.macos.stats_window import FONTS

APP = Path("/Applications/Natterpad.app")
COMMAND = APP / "Contents/MacOS/natterpad-command"
DATA = Path.home() / "Library/Application Support/Natterpad"
LOG = Path.home() / "Library/Logs/Natterpad/natterpad.log"
CRASHES = Path.home() / "Library/Logs/DiagnosticReports"
SPEECH = "The quick brown fox jumps over the lazy dog"
LINK = Path("/usr/local/bin/natterpad")
_NOT_ALLOWED = "-25211"  # macOS's error when a program may not use the menus of others
_TCC = "/Library/Application Support/com.apple.TCC/TCC.db"
# The requirement of some other program, as left behind by an older build of Natterpad.
_OLD_BUILD = "X'fade0c000000003000000001000000060000000200000012636f6d2e6170706c652e5465726d696e616c000000000003'"


def check(passed: object, what: str) -> None:
    if not passed:
        print(LOG.read_text() if LOG.exists() else "there is no log")
        sys.exit(f"FAILED: {what}")
    print("ok:", what, flush=True)


def run(*command: object) -> str:
    result = subprocess.run([str(part) for part in command], capture_output=True, text=True)
    return f"{result.stdout}{result.stderr}".strip()


def wait_until(happened: Callable[[], object], seconds: float = 30) -> bool:
    deadline = time.monotonic() + seconds
    while not happened():
        if time.monotonic() > deadline:
            return False
        pump(0.25)
    return True


def logged(text: str, times: int = 1) -> bool:
    return LOG.exists() and LOG.read_text().count(text) >= times


def running() -> bool:
    return bool(run("pgrep", "-x", "Natterpad"))


def edit_permissions(statement: str) -> str:
    result = run("sudo", "sqlite3", _TCC, statement)
    announce_change()
    return result


def announce_change() -> None:
    """As System Settings does when a switch is flicked."""
    NSDistributedNotificationCenter.defaultCenter().postNotificationName_object_userInfo_deliverImmediately_(
        "com.apple.accessibility.api", None, None, True)


def permission(service: str, requirement: str = "NULL") -> None:
    result = edit_permissions(
        "INSERT OR REPLACE INTO access (service, client, client_type, auth_value, auth_reason, auth_version, "
        f"csreq, indirect_object_identifier, flags) VALUES ('kTCCService{service}', '{IDENTIFIER}', 0, 2, 4, 1, "
        f"{requirement}, 'UNUSED', 0)")
    check(result == "", f"{service} is allowed")


def choose(item: str) -> str:
    """Click the menu bar icon, then an item. Returns the names of every item."""
    icon = 'tell application "System Events" to tell process "Natterpad"\nset icon to menu bar item 1 of menu bar (count of menu bars)\n'
    check(wait_until(lambda: _NOT_ALLOWED not in run("osascript", "-e", f"{icon}get name of icon\nend tell")),
          "this check may use the menu")  # macOS can refuse for a moment after permissions have changed
    subprocess.Popen(["osascript", "-e", f"{icon}click icon\nend tell"])
    pump(2)
    names = run("osascript", "-e", f"{icon}get name of menu items of menu 1 of icon\nend tell")
    screenshot(f"menu-{item or 'open'}")
    if item:
        print(run("osascript", "-e", f'{icon}click menu item "{item}" of menu 1 of icon\nend tell'))
    else:
        run("osascript", "-e", 'tell application "System Events" to key code 53')
    pump(1)
    return names


def click_in_window(area: tuple[float, float, float, float]) -> None:
    """With the mouse, in the middle of a part of the open page, which is as wide as the window."""
    place = run("osascript", "-e", 'tell application "System Events" to tell process "Natterpad" to get '
                "(position of window 1) & (size of window 1)")
    x, y, width, height = map(float, place.split(","))
    scale = width / WIDTH
    click(x + scale * (area[0] + area[2]) / 2, y + height - scale * (HEIGHT - (area[1] + area[3]) / 2))


def screenshot(name: str) -> None:
    run("screencapture", "-x", SCREENSHOTS / f"{name.replace(' ', '-').lower()}.png")


def install(image: Path) -> None:
    mount = Path("/tmp/natterpad-dmg")
    run("hdiutil", "attach", "-nobrowse", "-mountpoint", mount, image)
    check(sorted(item.name for item in mount.iterdir() if item.name[0] != ".") == ["Applications", "Natterpad.app"],
          "the disk image holds the app and a link to Applications")
    shutil.rmtree(APP, ignore_errors=True)
    run("ditto", mount / "Natterpad.app", APP)
    run("open", mount / "Natterpad.app")
    pump(5)
    screenshot("opened-from-disk-image")
    check(running() and not logged("waiting for"), "it does not start from the disk image")
    run("pkill", "-x", "Natterpad")
    run("hdiutil", "detach", "-force", mount)
    check(run("codesign", "--verify", "--deep", "--strict", APP) == "", "the signature is intact")
    signature = run("codesign", "-d", "-v", "--entitlements", "-", APP)
    check("runtime" in signature and "allow-dyld" not in signature, "it has the hardened runtime")
    check("audio-input" in signature and "audio-input" not in run("codesign", "-d", "--entitlements", "-", COMMAND),
          "only the app may use the microphone, not the command")
    print(signature, run("csrutil", "status"), run("spctl", "--assess", "-vv", APP), run("du", "-sh", APP), sep="\n")


def check_command() -> None:
    version = plistlib.loads((APP / "Contents/Info.plist").read_bytes())["CFBundleShortVersionString"]
    check(run(COMMAND, "--version") == version == run("uv", "version", "--short"), "every version is the same")
    run("sudo", "mkdir", "-p", LINK.parent)
    run("sudo", "ln", "-sfn", COMMAND, LINK)
    check("No stats yet" in run(LINK, "stats"), "the natterpad command runs through its link")
    pinged = subprocess.run([COMMAND, "mcp"], input='{"jsonrpc": "2.0", "id": 1, "method": "ping"}\n', capture_output=True,
                            text=True, timeout=30)
    check(pinged.stdout == '{"jsonrpc": "2.0", "id": 1, "result": {}}\n', "the MCP server answers")
    check("F20" in run(LINK, "settings", "set", "talk-key", "F21"), "a key that Macs lack is refused")


def refuse_foreign_code() -> None:
    """Natterpad has permissions that other programs lack, so its arguments must not let them run their code in it."""
    proof = Path("/tmp/natterpad-foreign-code")
    code = f"open({str(proof)!r}, 'w').close()"
    tracker = "from multiprocessing.resource_tracker import main"
    flags = ("-B", "-S", "-I")
    read, write = os.pipe()
    payload = pickle.dumps({}) + pickle.dumps(_Foreign(code))
    os.write(write, payload)
    os.close(write)
    attacks = {"a command": (*flags, "-c", code), "a longer helper": (*flags, "-c", f"{tracker};{code}"),
               "two commands": (*flags, "-c", f"{tracker};{code}", "-c", f"{tracker};main(0)"),
               "a worker": ("--multiprocessing-fork", "tracker_fd=0", f"pipe_handle={read}")}
    ran = []
    for name, arguments in attacks.items():
        proof.unlink(missing_ok=True)
        result = subprocess.run([APP / "Contents/MacOS/Natterpad", *arguments], pass_fds=[read], timeout=60,
                                stdin=subprocess.DEVNULL, capture_output=True, text=True)
        print(name, result.returncode, result.stderr[-300:])
        if proof.exists():
            ran.append(name)
    os.close(read)
    check(not ran, f"it runs no code from its arguments {ran or ''}")


class _Foreign:
    """Runs its code when it is unpickled."""

    def __init__(self, code: str) -> None:
        self._code = code

    def __reduce__(self):
        return exec, (self._code,)


def self_test(speech: Path) -> None:
    program = APP / "Contents/MacOS/Natterpad"
    helpers, errors = set(), Path("/tmp/self-test-errors")
    with errors.open("w") as file:
        test = subprocess.Popen([program, "--self-test", speech, SPEECH], stderr=file)
        while test.poll() is None:
            helpers.update(run("pgrep", "-fl", "resource_tracker").splitlines())
            time.sleep(0.2)
    print("Python's helpers:", helpers, errors.read_text())
    check(helpers and "usage:" not in errors.read_text(), "Python's own helper still runs")
    check(test.returncode == 0, "the self-test passes")
    print(LOG.read_text())
    LOG.unlink()


def allow_microphone() -> None:
    """Click Allow in macOS's own question, which can take a while to appear."""
    click = ('tell application "System Events" to tell process "UserNotificationCenter" '
             'to click button "Allow" of window 1')
    check(wait_until(lambda: run("osascript", "-e", click).startswith("button")), "the microphone is allowed")


def grant_permissions() -> None:
    permission("Accessibility", requirement=_OLD_BUILD)
    run("open", APP)
    check(wait_until(lambda: logged("waiting for the Microphone permission")), "it asks for the microphone")
    pump(3)
    screenshot("asks-for-microphone")
    names = choose("")
    check("Allow Microphone…" in names and "Allow Accessibility…" in names, f"the menu shows what is missing: {names}")
    allow_microphone()
    check(wait_until(lambda: logged("waiting for the Accessibility permission")), "it asks to control the Mac")
    pump(3)
    screenshot("asks-for-accessibility")
    rows = edit_permissions("SELECT auth_value FROM access WHERE service='kTCCServiceAccessibility' "
                            f"AND client='{IDENTIFIER}'")
    check(rows in ("", "0"), "the entry left by an older build is replaced")
    permission("Accessibility")
    check(wait_until(lambda: logged("dictation ready"), 60), "it restarts itself and becomes ready")
    screenshot("ready")
    check(not logged("Input Monitoring"), "the permission to type is enough to notice other keys")


def take_permission_away() -> None:
    print(run("tccutil", "reset", "Accessibility", IDENTIFIER))
    announce_change()
    pump(3)
    press(CODES["F13"], True)
    press(CODES["F13"], False)
    check(wait_until(lambda: logged("waiting for the Accessibility permission", 2)), "it notices a lost permission")
    check(logged("asking for the Accessibility") and not logged("asking for the Accessibility", 2),
          "it does not ask again by itself")
    choose("Allow Accessibility…")
    check(wait_until(lambda: logged("asking for the Accessibility", 2)), "it asks again from the menu")
    run("pkill", "-x", "System Settings")
    permission("Accessibility")
    check(wait_until(lambda: logged("dictation ready", 2), 60), "it recovers when the permission is back")


def dictate(speech: Path) -> None:
    create_au05()
    with wave.open(str(speech)) as file:
        audio = np.frombuffer(file.readframes(file.getnframes()), dtype=np.int16)
        rate = file.getframerate()
    cable = next(device["index"] for device in sd.query_devices() if "BlackHole" in device["name"])
    boxes = TextBoxes()
    pump(2)
    boxes.focus("first")
    press(CODES["F13"], True)
    pump(1)
    screenshot("listening")
    sd.play(audio, rate, device=cable)
    sd.wait()
    wait_until(lambda: boxes.read()["first"], 15)  # the test machines can be slower than speech
    during = boxes.read()["first"]
    press(CODES["F13"], False)
    pump(5)
    after = boxes.read()["first"]
    print(f"typed while speaking: {during!r}, after release: {after!r}")
    check(during, "words are typed while the key is held")
    check(re.findall(r"\w+", after.lower()) == SPEECH.lower().split() and after.endswith(" "),
          "the phrase is right after the key is released")
    press(CODES["F14"], True)
    press(CODES["F14"], False)
    check(boxes.read()["first"].split() == after.split()[:-1], "the cancel key deletes a word")
    boxes.focus("secret")
    press(CODES["F13"], True)
    pump(1)
    press(CODES["F13"], False)
    check(logged("not recording in a password field"), "it does not listen in a password field")
    boxes.focus("first")
    before = boxes.read()["first"]
    press(CODES["F13"], True)
    pump(1)
    boxes.focus("secret")
    boxes.focus("first")
    sd.play(audio, rate, device=cable)  # with the key still held
    sd.wait()
    press(CODES["F13"], False)
    pump(8)
    check(boxes.read() == {"first": before, "second": "", "secret": ""}, "moving to a password field ends the phrase")
    boxes.close()
    check(re.search(r"Words typed for you +9", run(COMMAND, "stats")), "the words are counted")
    written = "".join(path.read_text(errors="replace") for path in (LOG, *DATA.glob("*.*")) if path.is_file())
    check("fox" not in written.lower(), "what was said is in no file")


def use_menu() -> None:
    check("not on the Mac yet" in run(LINK, "battery"), "the battery command says it is not on the Mac")
    check("not on the Mac yet" in run(LINK, "settings", "set", "display", "popup"), "so does the pop-up setting")
    names = choose("Start at Login")
    print("menu:", names)
    check(IDENTIFIER in run("sudo", "sfltool", "dumpbtm"), "it is registered to start at login")
    choose("Settings")
    pump(5)
    screenshot("settings")
    windows = run("osascript", "-e", 'tell application "System Events" to get name of windows of process "Natterpad"')
    check(windows == "Natterpad" and not run("pgrep", "-x", "Terminal"), "Settings opens the window")
    click_in_window(next(click.area for click in draw_page(Page.SETTINGS, FONTS, 1.0).clicks
                         if click.action == ("open", "settings")))
    pump(5)
    screenshot("advanced-settings")
    check(run("pgrep", "-x", "Terminal"), "Advanced settings opens a terminal")
    run("pkill", "-x", "Terminal")
    print(run(COMMAND, "settings", "set", "talk-key", "F15"))
    print(run(LINK, "restart"))
    check(wait_until(lambda: logged("dictation ready", 3), 60), "the restart command works")
    choose("Restart")
    check(wait_until(lambda: logged("dictation ready", 4), 60), "Restart in the menu works")
    print(run("osascript", "-e", f'quit app id "{IDENTIFIER}"'))
    check(wait_until(lambda: not running()), "it quits when macOS asks, as at log out")
    run("open", APP)
    check(wait_until(lambda: logged("dictation ready", 5), 60), "it starts again")
    choose("Quit Natterpad")
    check(wait_until(lambda: not running()), "Quit in the menu works")
    check(not re.search("ERROR|Traceback", LOG.read_text()), "the log has no errors")
    print(LOG.read_text())
    check(not list(CRASHES.glob("*ibe*ey*")), "nothing crashed")


if __name__ == "__main__":
    disk_image, SCREENSHOTS = Path(sys.argv[1]), Path(sys.argv[2])
    SCREENSHOTS.mkdir(exist_ok=True)
    install(disk_image)
    IDENTIFIER = plistlib.loads((APP / "Contents/Info.plist").read_bytes())["CFBundleIdentifier"]
    wav = Path(os.environ["RUNNER_TEMP"], "speech.wav")
    run("say", "-o", wav, "--file-format=WAVE", "--data-format=LEI16@16000", SPEECH)
    refuse_foreign_code()
    check_command()
    self_test(wav)
    grant_permissions()
    dictate(wav)
    take_permission_away()
    use_menu()
