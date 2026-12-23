import os
import sys
import tempfile
import unittest
from functools import partial
from unittest import mock

from natterpad.talk_keys import TalkKey, TalkKeys

if sys.platform == "linux":
    from natterpad.linux import app
    from natterpad.linux.app import claim_instance, show_room


@unittest.skipUnless(sys.platform == "linux", "Linux only")
class InstanceTest(unittest.TestCase):
    def test_only_one_copy_runs(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, XDG_RUNTIME_DIR=folder):
            with claim_instance(), self.assertRaises(SystemExit):
                claim_instance()
            claim_instance().close()


@unittest.skipUnless(sys.platform == "linux", "Linux only")
class RoomTest(unittest.TestCase):
    def test_the_notice_goes_once_there_is_room(self):
        for shows_words in (True, False):
            sessions, popup = mock.Mock(**{"show_again.return_value": shows_words}), mock.Mock()
            tray = mock.Mock()
            show_room(sessions, popup, tray, "Close an app")
            tray.change.assert_called_with(problem="Close an app")
            popup.show.assert_called_once()
            popup.hide.assert_not_called()
            show_room(sessions, popup, tray, None)
            tray.change.assert_called_with(problem="")
            self.assertEqual(popup.hide.called, not shows_words, "the pop-up is not for words in live mode")


class _Stop(Exception):
    """Ends a loop that never does."""


@unittest.skipUnless(sys.platform == "linux", "Linux only")
class KeypadTest(unittest.TestCase):
    def follow(self, session, talk_keys):
        """The keypad is found once, and is then unplugged."""
        tray = mock.Mock()
        released = partial(app.release, TalkKey.KEYPAD, talk_keys, session, tray)
        with mock.patch.multiple(app, wait_for_keyboard=mock.Mock(side_effect=[mock.Mock(), _Stop]), UInput=mock.Mock(),
                                 Keypad=mock.Mock(return_value=mock.Mock(run=mock.Mock(side_effect=OSError))),
                                 RESCAN_SECONDS=0), \
                self.assertLogs("natterpad", "WARNING"), self.assertRaises(_Stop):
            app.follow_keypad(mock.Mock(), released, session, tray)
        return tray

    def test_unplugging_ends_only_its_own_phrase(self):
        for key, ended in ((TalkKey.KEYPAD, True), (TalkKey.KEYBOARD, False)):
            session, talk_keys = mock.Mock(listening=False), TalkKeys()
            talk_keys.press(key, session)
            tray = self.follow(session, talk_keys)
            self.assertEqual(session.release.called, ended, key)
            self.assertEqual(mock.call(listening=False) in tray.change.mock_calls, ended, key)

    def test_the_key_decides_the_microphone(self):
        for key, name in ((TalkKey.KEYPAD, "start_recording"), (TalkKey.KEYBOARD, "start_other_recording")):
            talk_keys = TalkKeys()
            talk_keys.used = key
            openers = {opener: mock.Mock(return_value=None) for opener in ("start_recording", "start_other_recording")}
            with mock.patch.multiple(app, **openers):
                self.assertIsNone(app.record(mock.Mock(), talk_keys))
            self.assertEqual([opener for opener, used in openers.items() if used.called], [name])


if __name__ == "__main__":
    unittest.main()
