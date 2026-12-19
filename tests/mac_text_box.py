"""Two windows with a text box each, and a password field, for the Mac tests to type into.

Each line of input is a command: `focus first`, `focus second`, `focus secret` or `read`.
It is answered with a JSON object of what every box holds.
"""
import json
import sys
import threading

from AppKit import (
    NSApplication, NSApplicationActivationPolicyRegular, NSBackingStoreBuffered, NSMakeRect,
    NSSecureTextField, NSTextView, NSWindow, NSWindowStyleMaskTitled,
)
from PyObjCTools import AppHelper


class Boxes:
    def __init__(self) -> None:
        first, self._first = _window("First", 100)
        second, self._second = _window("Second", 500)
        self._secret = NSSecureTextField.alloc().initWithFrame_(NSMakeRect(0, 0, 300, 24))
        first.contentView().addSubview_(self._secret)
        self._places = {"first": (first, self._first), "second": (second, self._second),
                        "secret": (first, self._secret)}

    def answer(self, line: str) -> None:
        command, _, place = line.strip().partition(" ")
        if command == "focus" and not self._focus(place):
            AppHelper.callLater(0.2, self.answer, line)  # macOS may ignore an app that has only just started
            return
        print(json.dumps({"first": str(self._first.string()), "second": str(self._second.string()),
                          "secret": str(self._secret.stringValue())}), flush=True)

    def _focus(self, place: str) -> bool:
        window, box = self._places[place]
        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
        window.makeKeyAndOrderFront_(None)
        window.makeFirstResponder_(box)
        return window.isKeyWindow()


def _window(title: str, left: int) -> tuple[NSWindow, NSTextView]:
    window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
        NSMakeRect(left, 200, 350, 300), NSWindowStyleMaskTitled, NSBackingStoreBuffered, False)
    window.setTitle_(title)
    box = NSTextView.alloc().initWithFrame_(NSMakeRect(0, 30, 350, 270))
    for turn_off in (box.setAutomaticQuoteSubstitutionEnabled_, box.setAutomaticDashSubstitutionEnabled_,
                     box.setAutomaticTextReplacementEnabled_, box.setAutomaticSpellingCorrectionEnabled_):
        turn_off(False)
    window.contentView().addSubview_(box)
    return window, box


def _listen(boxes: Boxes) -> None:
    for line in sys.stdin:
        AppHelper.callAfter(boxes.answer, line)
    AppHelper.callAfter(AppHelper.stopEventLoop)


if __name__ == "__main__":
    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(NSApplicationActivationPolicyRegular)
    threading.Thread(target=_listen, args=(Boxes(),), daemon=True).start()
    AppHelper.runEventLoop()
