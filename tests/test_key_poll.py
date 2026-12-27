"""The talk and cancel keys, watched without the keyboard hook. Runs on every platform."""
import unittest

from natterpad.desktop.actions import Action
from natterpad.windows.key_filter import KeyFilter
from natterpad.windows.key_poll import HOOK_RENEW_MS, HookKeeper, KeyPoll

VK_F13, VK_F14, VK_A = 0x7C, 0x7D, 0x41


class KeyPollTest(unittest.TestCase):
    def setUp(self):
        self.seen = []
        self.down = {VK_F13: False, VK_F14: False, VK_A: False}
        self.asked = []
        self.time_ms = 0
        self.skip = set()
        self.missed = 0
        self.keys = KeyFilter(self.seen.append, "F13", "F14", lambda: False)
        self.poll = KeyPoll(self.keys, self._is_down, lambda: self.time_ms, lambda vk: vk in self.skip,
                            self._on_missed, settle=lambda: None)
        self.poll.look()  # remembers that the keys are up

    def _is_down(self, vk):
        self.asked.append(vk)
        return self.down[vk]

    def _on_missed(self):
        self.missed += 1

    def change(self, vk, down, time_ms):
        self.down[vk] = down
        self.time_ms = time_ms
        self.poll.look()

    def test_a_press_the_hook_missed_still_starts(self):
        self.change(VK_F13, True, 20)
        self.change(VK_F13, False, 80)
        self.assertEqual(self.seen, [Action.PRESS, Action.RELEASE])
        self.assertEqual(self.missed, 2)

    def test_a_missed_release_is_noticed_and_the_next_press_starts(self):
        self.keys.handle(VK_F13, True, 0)
        self.change(VK_F13, True, 20)  # still held, as the hook already said
        self.change(VK_F13, False, 40)  # the hook missed the release
        self.change(VK_F13, True, 80)  # a fresh press within the repeat window
        self.assertEqual([action for action in self.seen if action is not Action.STILL_HELD],
                         [Action.PRESS, Action.RELEASE, Action.PRESS])
        self.assertEqual(self.missed, 2)

    def test_the_cancel_key_is_watched_too(self):
        self.change(VK_F14, True, 20)
        self.change(VK_F14, False, 40)
        self.assertEqual(self.seen, [Action.CANCEL, Action.CANCEL_RELEASE])
        self.assertEqual(self.missed, 2)

    def test_no_other_key_is_looked_at(self):
        self.asked.clear()
        self.down[VK_A] = True
        self.change(VK_F13, False, 20)
        self.assertEqual(set(self.asked), {VK_F13, VK_F14})
        self.assertEqual(self.seen, [])
        self.assertEqual(self.missed, 0)

    def test_natterpads_own_keys_are_left_alone(self):
        self.skip.add(VK_F13)
        self.change(VK_F13, True, 20)
        self.change(VK_F13, False, 40)
        self.assertEqual(self.seen, [])
        self.assertEqual(self.missed, 0)

    def test_a_press_just_after_an_ignored_key_is_not_forgotten(self):
        self.skip.add(VK_F13)
        self.change(VK_F13, True, 20)
        self.skip.discard(VK_F13)
        self.time_ms = 30
        self.poll.look()  # still down, and the hook never delivered it
        self.assertEqual(self.seen, [Action.PRESS])
        self.assertEqual(self.missed, 1)

    def test_the_keyboard_key_is_not_watched(self):
        keys = KeyFilter(self.seen.append, "F13", "F14", lambda: False, "F9")
        asked = []
        poll = KeyPoll(keys, lambda vk: asked.append(vk) or False, lambda: 0, settle=lambda: None)
        poll.look()
        self.assertEqual(set(asked), {VK_F13, VK_F14})
        self.assertNotIn(0x78, asked)  # F9

    def test_a_healthy_hook_is_not_treated_as_dropped(self):
        """The hook delivered the press and release, so the watch must not ask for a reinstall."""
        self.keys.handle(VK_F13, True, 0)
        self.change(VK_F13, True, 20)
        self.keys.handle(VK_F13, False, 40)
        self.change(VK_F13, False, 50)
        for time_ms in range(100, 5_000, 20):  # five seconds of ordinary polling
            self.time_ms = time_ms
            self.poll.look()
        self.assertEqual(self.missed, 0)
        self.assertEqual([action for action in self.seen if action is not Action.STILL_HELD],
                         [Action.PRESS, Action.RELEASE])


class HookKeeperTest(unittest.TestCase):
    def test_the_hook_is_not_reinstalled_every_second_while_it_is_healthy(self):
        installs = []
        keeper = HookKeeper(lambda: installs.append(True))
        keeper.install()
        self.assertEqual(HOOK_RENEW_MS, 30_000)
        for elapsed_ms in (1_000, 2_000, 5_000, 29_999):
            self.assertFalse(keeper.due(elapsed_ms), elapsed_ms)
        self.assertEqual(len(installs), 1)
        self.assertTrue(keeper.due(30_000))

    def test_a_missed_press_or_release_reinstalls_the_hook_on_demand(self):
        installs = []
        keeper = HookKeeper(lambda: installs.append(True))
        keeper.install()
        with self.assertLogs("natterpad.windows.key_poll", "WARNING") as logs:
            keeper.missed()
        self.assertEqual(len(installs), 2)
        self.assertEqual(logs.output, [
            "WARNING:natterpad.windows.key_poll:the keyboard hook appeared dropped and was reinstalled on demand",
        ])


if __name__ == "__main__":
    unittest.main()
