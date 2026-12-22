import os
import sys
import tempfile
import unittest
from unittest import mock

if sys.platform == "linux":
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


if __name__ == "__main__":
    unittest.main()
