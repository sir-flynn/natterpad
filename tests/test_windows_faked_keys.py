"""Keys that a program sends, through the real keyboard hook. Needs Windows."""
import queue
import sys
import time
import unittest

if sys.platform != "win32":
    raise unittest.SkipTest("Windows only")

from natterpad.desktop.actions import Action
from natterpad.windows.key_filter import KeyFilter
from natterpad.windows.keyboard_hook import KeyboardHook
from natterpad.windows.typer import _send, _tap

_VK_F9, _SCAN_F9 = 0x78, 0x43


class FakedKeysTest(unittest.TestCase):
    def tap(self, **options):
        """What Natterpad makes of F9 from another program."""
        seen = queue.Queue()
        KeyboardHook(KeyFilter(seen.put, "F13", "F14", lambda: False, "F9"), **options).start()
        events = _tap(_VK_F9, _SCAN_F9)
        for event in events:
            event.union.ki.dwExtraInfo = 0
        _send(events)
        time.sleep(0.5)
        return list(seen.queue)

    def test_another_program_cannot_start_the_microphone(self):
        self.assertEqual(self.tap(), [Action.OTHER])
        self.assertEqual(self.tap(takes_faked=True), [Action.KEYBOARD_PRESS, Action.KEYBOARD_RELEASE])


if __name__ == "__main__":
    unittest.main()
