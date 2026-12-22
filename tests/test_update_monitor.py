"""When the app looks for updates, and what the user is told."""
import time
import unittest
from unittest import mock

from natterpad import settings
from natterpad.sessions import Sessions
from natterpad.updates import monitor, state
from natterpad.updates.monitor import UpdateMonitor
from natterpad.version import parse
from tests.update_case import LATEST, NEWER, UpdateCase, describe, signed


class MonitorTest(UpdateCase):
    def setUp(self):
        super().setUp()
        self.events = []
        self.monitor = UpdateMonitor(lambda: self.events.append("idle"),
                                     lambda version, news: self.events.append((str(version), news)))

    def look(self):
        self.events.clear()
        self.monitor.look()
        return self.events

    def test_the_user_is_told_once_for_each_version(self):
        self.publish(signed(describe()))
        self.assertEqual(self.look(), ["idle", "idle", (NEWER, True)], "it waits before asking and before telling")
        self.assertEqual(self.look(), [], "once a day")
        self.assertEqual(len(self.github.requests), 1)
        state.save(state.State(time.time() - 25 * 3600, state.load().told))
        self.assertEqual(self.look()[-1], (NEWER, False))
        self.publish(signed(describe("9.0.2")))
        state.save(state.State(time.time() + 1e6, state.load().told))  # the clock was wrong
        self.assertEqual(self.look()[-1], ("9.0.2", True))

    def test_the_setting_turns_it_off_at_once(self):
        settings.change("updates", "off")
        self.assertEqual(self.look(), [])
        self.assertEqual(self.github.requests, [])
        settings.change("updates", "on")
        self.look()
        self.assertEqual(len(self.github.requests), 1)

    def test_being_offline_is_silent_and_tried_again_later(self):
        self.github.answers[LATEST] = lambda request: request.send_error(503)
        with self.assertNoLogs("natterpad.updates", "INFO"):
            self.assertEqual(self.look(), ["idle"])
        self.assertEqual(self.look(), [], "not again straight away")
        self.publish(signed(describe()))
        with mock.patch.object(monitor.time, "monotonic", return_value=time.monotonic() + 3601):
            self.assertEqual(self.look()[-1], (NEWER, True))

    def test_a_refused_release_is_logged_and_not_shown(self):
        self.publish(signed(describe())[:-1])
        with self.assertLogs("natterpad", "WARNING"):
            self.assertEqual(self.look(), ["idle"])

    def test_damaged_notes_start_again(self):
        state.save(state.State(5.0, parse("1.2.3")))
        self.assertEqual(state.load(), (5.0, (1, 2, 3)))
        for text in ("", "[]", '{"checked": "x", "told": null}', '{"checked": 1, "told": "latest"}'):
            state._FILE.write_text(text)
            self.assertEqual(state.load(), state.State())


class PauseTest(unittest.TestCase):
    def test_no_phrase_starts_while_an_update_replaces_the_app(self):
        session = mock.Mock(busy=True)
        sessions = Sessions(session)
        self.assertFalse(sessions.pause())
        sessions.press()
        session.press.assert_called_once()
        session.busy = False
        self.assertTrue(sessions.pause())
        sessions.press()
        session.press.assert_called_once()
        sessions.resume()
        sessions.press()
        self.assertEqual(session.press.call_count, 2)


if __name__ == "__main__":
    unittest.main()
