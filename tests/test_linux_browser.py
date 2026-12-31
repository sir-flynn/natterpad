"""What a real browser says about a page like WhatsApp Web's, on a hidden screen and with an accessibility service that
nobody else uses.

It starts a browser, so it runs only if NATTERPAD_TEST_BROWSER names one, such as google-chrome or firefox, and only
in a container or on a computer for tests. It also needs Xvfb, openbox and xdotool.
"""
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

_BROWSER = os.environ.get("NATTERPAD_TEST_BROWSER")
if not _BROWSER:
    raise unittest.SkipTest("starts a browser, so only if NATTERPAD_TEST_BROWSER names one")

from natterpad.linux import focus, text_box
from natterpad.writing_style import Style, in_app, pick
from tests.hidden_screen import Screen
from tests.private_bus import start_bus

_SERVICE = "/usr/libexec/at-spi-bus-launcher"
_SECONDS = 40  # for a browser to start on a busy computer
_OLD_NAME = 3  # seconds that the last chat may still be named, until the browser has dealt with a key
_MESSAGES = 1500
_DEEP = 40  # elements around the box
_ROW = '<div role="row"><span>Message {0} with some words</span><button aria-label="React {0}">+</button></div>'
_PAGE = f"""<!DOCTYPE html><html lang="en"><meta charset="utf-8"><title>(3) WhatsApp</title>
<div id="search" contenteditable="true" role="textbox" aria-label="Search or start a new chat">?</div>
<div style="height: 300px; overflow: auto">{"".join(map(_ROW.format, range(_MESSAGES)))}</div>
{"<div role='group'>" * _DEEP}<div id="box" contenteditable="true" role="textbox"
aria-label="Type a message to Mum">SECRET</div>{"</div>" * _DEEP}
<script>
const go = id => document.getElementById(id).focus();
go("box");
addEventListener("keydown", event => {{
    if (/^F\\d$/.test(event.key)) event.preventDefault();  // F6 and F7 mean something to browsers, F4 to openbox
    if (event.key === "F2") document.getElementById("box").setAttribute("aria-label", "Type a message to Sam");
    if (event.key === "F6") go("search");
    if (event.key === "F8") go("box");
    if (event.key === "F7") {{  // another chat may also bring a box of its own
        const old = document.getElementById("box"), box = old.cloneNode(true);
        box.setAttribute("aria-label", "Type a message to Mum");
        old.replaceWith(box);
        box.focus();
    }}
    if (event.key === "F9") document.activeElement.blur();
}});
</script></html>"""
_FIREFOX = """user_pref("browser.shell.checkDefaultBrowser", false);
user_pref("datareporting.policy.dataSubmissionEnabled", false);
user_pref("browser.aboutwelcome.enabled", false);
user_pref("termsofuse.bypassNotification", true);
user_pref("browser.preonboarding.enabled", false);
"""
_MUM = Style("WhatsApp", "Mum", "xx", full_stop=False)
_ALL = Style("WhatsApp", full_stop=False)


class BrowserTest(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(home.cleanup)
        self.home = Path(home.name)
        environment = mock.patch.dict(os.environ, {
            "PATH": "/usr/bin:/bin", "HOME": home.name, "XDG_RUNTIME_DIR": home.name, "GSETTINGS_BACKEND": "memory",
            "LANG": "C.UTF-8", "DBUS_SESSION_BUS_ADDRESS": start_bus(self),
            "DISPLAY": Screen(self, 1280, 900).name}, clear=True)
        environment.start()
        self.addCleanup(environment.stop)
        self.start("openbox")
        self.start(_SERVICE, "--launch-immediately", "--a11y=1")
        self.wait_for(lambda: [*self.home.glob("at-spi/bus*")], "the accessibility service")
        helper, box = focus._Helper(), text_box.TextBox(focus._start_lookup)
        self.addCleanup(helper._stop)
        self.addCleanup(box._stop)
        for name, new in (("_helper", helper), ("_text_box", box)):
            patcher = mock.patch.object(focus, name, new)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.helper, self.box, self.desktop = helper, box, focus.DesktopFocus()
        self.open_page()

    def start(self, *command):
        process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)

    def open_page(self):
        page = self.home / "page.html"
        page.write_text(_PAGE)
        profile = self.home / "profile"
        profile.mkdir()
        if "firefox" in _BROWSER:
            (profile / "user.js").write_text(_FIREFOX)
            self.start(_BROWSER, "--no-remote", "--profile", str(profile), page.as_uri())
        else:
            self.start(_BROWSER, "--no-sandbox", "--no-first-run", "--no-default-browser-check", "--disable-gpu",
                       "--disable-dev-shm-usage", "--password-store=basic", f"--user-data-dir={profile}", page.as_uri())
        self.wait_for(lambda: "WhatsApp" in self.desktop.place()[1], "the page")
        time.sleep(2)  # nothing says when it is complete, and asking it would wake the browser

    def wait_for(self, happened, what):
        deadline = time.monotonic() + _SECONDS
        while not happened():
            self.assertLess(time.monotonic(), deadline, f"{what} didn't start")
            time.sleep(0.05)

    def press(self, *keys):
        for key in keys:
            subprocess.run(["xdotool", "key", key], check=True)
            time.sleep(0.5)

    def style(self):
        """As the pop-up looks it up."""
        return pick(in_app((_MUM, _ALL), *self.desktop.place()), self.desktop.text_box())

    def wake(self):
        """What happens when the key is pressed. The user then speaks."""
        began = time.monotonic()
        first = self.desktop.text_box()
        self.assertLess(time.monotonic() - began, 0.3)
        self.assertIn(first, ("", "Type a message to Mum"))
        time.sleep(1)

    def expect(self, name, style, what=None):
        """A slow computer may say for long that the box is unknown, but another one's name only for a moment."""
        began = time.monotonic()
        while (found := (self.desktop.text_box(), self.style())) != (name, style):
            waited = time.monotonic() - began
            self.assertLess(waited, _SECONDS, f"{found} instead of {name}, {style}: {what}")
            if found[0] not in ("", name) or found[1] == _MUM != style:
                self.assertLess(waited, _OLD_NAME, f"still {found}: {what}")
            time.sleep(0.05)
        for _ in range(5):  # "unknown" can come in between, but never another person
            self.assertIn(self.desktop.text_box(), ("", name), what)

    def test_the_person_is_known_only_while_their_box_is_in_use(self):
        mum = "Type a message to Mum"
        self.wake()
        self.expect(mum, _MUM)
        self.press("F6")
        self.expect("Search or start a new chat", _ALL)
        self.press("F8")
        self.expect(mum, _MUM)
        self.press("ctrl+l")
        self.expect("", _ALL, "the address bar")
        subprocess.run(["xdotool", "mousemove", "600", "300", "click", "1"], check=True)  # on a message
        self.press("F8")
        self.expect(mum, _MUM)
        self.press("F9")
        self.expect("", _ALL, "no box at all")
        self.press("F8")
        self.expect(mum, _MUM)
        self.press("F2")
        self.expect("Type a message to Sam", _ALL)
        self.press("F7")
        self.expect(mum, _MUM)
        self.press("ctrl+t")
        self.expect("", None, "a new tab")

    def test_a_browser_that_hangs_costs_no_more_than_the_limit(self):
        self.wake()
        self.expect("Type a message to Mum", _MUM)
        process = self.box._proc
        self.signal_browser("STOP")
        for _ in range(3):
            began = time.monotonic()
            self.assertEqual(self.desktop.text_box(), "")
            self.assertLess(time.monotonic() - began, 0.3)
        self.signal_browser("CONT")
        self.wait_for(lambda: self.desktop.text_box() == "Type a message to Mum", "the browser")
        self.assertIs(self.box._proc, process)

    def signal_browser(self, name):
        subprocess.run(["pkill", f"-{name}", "-f", str(self.home / "profile")], check=True)

    def test_how_long_it_takes(self):
        """For somebody to read, as a busy computer may be slower."""
        began, answers = time.monotonic(), []
        while time.monotonic() - began < _SECONDS and "Type a message to Mum" not in answers:
            answers.append(self.desktop.text_box())
        cold = time.monotonic() - began
        times, known = [], 0
        for _ in range(50):
            began = time.monotonic()
            answer = self.desktop.text_box()
            times.append(time.monotonic() - began)
            self.assertIn(answer, ("", "Type a message to Mum"))
            known += bool(answer)
        self.assertTrue(known)
        print(f"\n{_BROWSER}: {self.desktop.place()}, first known after {cold * 1000:.0f} ms and {len(answers)} "
              f"questions, then {known} of 50 times, in {sorted(times)[25] * 1000:.0f} ms, at most "
              f"{max(times) * 1000:.0f} ms")


if __name__ == "__main__":
    unittest.main()
