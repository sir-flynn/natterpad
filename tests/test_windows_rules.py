"""Windows decisions that need no Windows, so they are tested on every platform."""
import unittest

from natterpad.desktop.actions import Action
from natterpad.windows.key_filter import VK_ESCAPE, VK_RETURN, VK_TAB, KeyFilter

VK_F4, VK_F13, VK_F14, VK_F15 = 0x73, 0x7C, 0x7D, 0x7E


class KeyFilterTest(unittest.TestCase):
    def setUp(self):
        self.seen = []
        self.typing = False
        self.keys = KeyFilter(self.seen.append, "F13", "F14", lambda: self.typing)

    def test_hold_to_talk_ignores_repeats(self):
        self.assertTrue(self.keys.handle(VK_F13, True, 0))
        self.assertTrue(self.keys.handle(VK_F13, True, 1000))
        self.assertTrue(self.keys.handle(VK_F13, True, 1030))
        self.assertTrue(self.keys.handle(VK_F13, False, 1060))
        self.assertEqual(self.seen, [Action.PRESS, Action.STILL_HELD, Action.STILL_HELD, Action.RELEASE])

    def test_other_keys_can_be_chosen(self):
        keys = KeyFilter(self.seen.append, "F15", "none", lambda: False)
        self.assertTrue(keys.handle(VK_F15, True, 0))
        self.assertFalse(keys.handle(VK_F13, True, 0))
        self.assertFalse(keys.handle(VK_F14, True, 0))
        self.assertEqual(self.seen, [Action.PRESS, Action.OTHER, Action.OTHER])

    def test_each_talk_key_says_which_it_is(self):
        keys = KeyFilter(self.seen.append, "F13", "F14", lambda: False, "F4")
        for vk in (VK_F4, VK_F13):
            for time_ms, down in ((0, True), (500, True), (600, False)):
                self.assertTrue(keys.handle(vk, down, time_ms))
        self.assertEqual(self.seen, [Action.KEYBOARD_PRESS, Action.KEYBOARD_STILL_HELD, Action.KEYBOARD_RELEASE,
                                     Action.PRESS, Action.STILL_HELD, Action.RELEASE])

    def test_without_a_keyboard_key_none_is_taken(self):
        for vk in range(256):
            self.keys.handle(vk, True, 0)
        self.assertNotIn(Action.KEYBOARD_PRESS, self.seen)

    def test_a_shortcut_with_the_keyboard_key_belongs_to_the_window(self):
        keys = KeyFilter(self.seen.append, "F13", "F14", lambda: False, "F4")
        self.assertFalse(keys.handle(VK_F4, True, 0, alt=True))
        self.assertFalse(keys.handle(VK_F4, True, 500), "Alt was let go first")
        self.assertFalse(keys.handle(VK_F4, False, 600))
        self.assertEqual(self.seen, [Action.OTHER, Action.OTHER])
        self.assertTrue(keys.handle(VK_F4, True, 700))
        self.assertTrue(keys.handle(VK_F4, True, 1200, shift_or_ctrl=True), "it is still the same press")
        self.assertTrue(keys.handle(VK_F4, False, 1300, shift_or_ctrl=True))
        self.assertEqual(self.seen[2:], [Action.KEYBOARD_PRESS, Action.KEYBOARD_STILL_HELD, Action.KEYBOARD_RELEASE])

    def test_other_programs_cannot_press_the_keyboard_key(self):
        keys = KeyFilter(self.seen.append, "F13", "F14", lambda: False, "F4")
        for down in (True, False):
            self.assertFalse(keys.handle(VK_F4, down, 0, faked=True))
        self.assertEqual(self.seen, [Action.OTHER])
        self.assertTrue(keys.handle(VK_F4, True, 100))
        self.assertFalse(keys.handle(VK_F4, False, 200, faked=True), "nor let go of it")
        self.assertTrue(keys.handle(VK_F4, False, 300))
        self.assertTrue(keys.handle(VK_F13, True, 400, faked=True), "Ulanzi Studio sends this one")
        self.assertEqual(self.seen, [Action.OTHER, Action.KEYBOARD_PRESS, Action.KEYBOARD_RELEASE, Action.PRESS])

    def test_the_keyboard_key_can_be_turned_off(self):
        keys = KeyFilter(self.seen.append, "F13", "F14", lambda: False, "F4")
        keys.use("F13", "F14")
        self.assertFalse(keys.handle(VK_F4, True, 0))
        self.assertEqual(self.seen, [Action.OTHER])

    def test_enter_is_kept_while_a_phrase_is_on_its_way(self):
        self.typing = True
        self.assertTrue(self.keys.handle(VK_RETURN, True, 0))
        self.typing = False
        self.assertTrue(self.keys.handle(VK_RETURN, True, 500), "its repeats are kept too")
        self.assertTrue(self.keys.handle(VK_RETURN, False, 600))
        self.assertEqual(self.seen, [Action.CONFIRM])
        self.assertFalse(self.keys.handle(VK_RETURN, True, 700))
        self.typing = True
        self.assertFalse(self.keys.handle(VK_RETURN, False, 750), "its press was passed on")
        self.assertFalse(self.keys.handle(VK_RETURN, True, 800, shift_or_ctrl=True))
        self.assertEqual(self.seen, [Action.CONFIRM, Action.OTHER, Action.OTHER])

    def test_an_enter_held_since_before_the_phrase_is_passed_on(self):
        self.assertFalse(self.keys.handle(VK_RETURN, True, 0))
        self.typing = True
        self.assertFalse(self.keys.handle(VK_RETURN, True, 500))
        self.assertFalse(self.keys.handle(VK_RETURN, False, 600))
        self.assertNotIn(Action.CONFIRM, self.seen)

    def test_volume_keys_do_not_touch_the_text(self):
        self.assertFalse(self.keys.handle(0xAF, True, 0))
        self.assertEqual(self.seen, [])

    def test_keys_change_after_a_missed_release(self):
        self.keys.handle(0x7C, True, 0)
        self.keys.use("F15", "F14")
        self.assertFalse(self.keys.handle(0x7E, True, 1000), "it may still be held")
        self.assertTrue(self.keys.handle(0x7E, True, 2000))
        self.assertEqual(self.seen, [Action.PRESS, Action.OTHER, Action.PRESS])

    def test_keys_change_once_the_old_ones_are_up(self):
        self.assertTrue(self.keys.handle(0x7C, True, 0))
        self.keys.use("F15", "none")
        self.assertTrue(self.keys.handle(0x7C, False, 100))
        self.assertFalse(self.keys.handle(0x7C, True, 200))
        self.assertTrue(self.keys.handle(0x7E, True, 300))
        self.assertEqual(self.seen, [Action.PRESS, Action.RELEASE, Action.OTHER, Action.PRESS])

    def test_press_after_a_missed_release(self):
        self.keys.handle(VK_F13, True, 2**32 - 100)
        self.keys.handle(VK_F13, True, 5000)
        self.assertEqual(self.seen, [Action.PRESS, Action.RELEASE, Action.PRESS])

    def test_a_fresh_press_after_the_key_is_seen_up_starts_again(self):
        """A missed key-up must not turn the next press into a repeat."""
        self.keys.handle(VK_F13, True, 0)
        self.keys.handle(VK_F13, False, 40)  # the release the hook missed, seen another way
        self.keys.handle(VK_F13, True, 80)
        self.assertEqual(self.seen, [Action.PRESS, Action.RELEASE, Action.PRESS])

    def test_cancel_once_per_press(self):
        for time_ms, down in ((0, True), (500, True), (600, False), (700, True)):
            self.assertTrue(self.keys.handle(VK_F14, down, time_ms))
        self.assertEqual(self.seen, [Action.CANCEL, Action.CANCEL_RELEASE, Action.CANCEL])

    def test_other_keys_are_noted_and_passed_on(self):
        self.assertFalse(self.keys.handle(0x41, True, 0))
        self.assertFalse(self.keys.handle(0x41, False, 10))
        self.assertEqual(self.seen, [Action.OTHER])

    def test_switching_windows_is_not_an_edit(self):
        self.keys.handle(0xA4, True, 0, alt=True)
        self.keys.handle(VK_TAB, True, 10, alt=True)
        self.keys.handle(VK_ESCAPE, True, 20, alt=True)
        self.keys.handle(0x31, True, 30, win=True)
        self.assertEqual(self.seen, [])
        self.keys.handle(VK_TAB, True, 40)
        self.assertEqual(self.seen, [Action.OTHER])
