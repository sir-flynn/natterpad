"""Which key owns a phrase, and which microphone it opens."""
import queue
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from natterpad import consent, microphones
from natterpad.config import OTHER_MAX_RECORDING_SECONDS
from natterpad.talk_keys import TalkKey, TalkKeys

_HEADSET = "Headset of Somebody"
_AU05 = "Microphone (AU05)"


class _SoundDevice(SimpleNamespace):
    """PortAudio with made-up microphones, of which the last is the default one."""

    def __init__(self):
        super().__init__(RawInputStream=mock.Mock(), PortAudioError=OSError, _terminate=mock.Mock(),
                         _initialize=mock.Mock(), names=[_HEADSET])

    def query_devices(self, index=None):
        devices = [{"index": number, "name": name, "hostapi": 0, "max_input_channels": 1}
                   for number, name in enumerate(self.names)]
        return devices if index is None else devices[index]

    def query_hostapis(self):
        return [{"name": "test", "default_input_device": len(self.names) - 1}]


_SOUND = _SoundDevice()
with mock.patch.dict(sys.modules, sounddevice=_SOUND):
    from natterpad.desktop import engine
    from natterpad.desktop.actions import Action
    from natterpad.desktop.microphone import AudioSystem, Microphone


class _Session:
    def __init__(self, record=lambda: True):
        self.listening = self.busy = False
        self._record = record

    def press(self):
        self.listening = self.busy = bool(self._record())

    def release(self):
        self.listening = False

    def cancel(self):
        pass


class _Engine(engine.Engine):
    def _load_model(self, report): ...

    def _start_keys(self, emit): ...

    def _change_keys(self): ...

    def _release_missed(self):
        return False


class TalkKeysTest(unittest.TestCase):
    def test_only_the_key_that_started_a_phrase_ends_it(self):
        for first, second in ((TalkKey.KEYPAD, TalkKey.KEYBOARD), (TalkKey.KEYBOARD, TalkKey.KEYPAD)):
            keys, session = TalkKeys(), _Session()
            self.assertTrue(keys.press(first, session))
            self.assertFalse(keys.press(second, session))
            self.assertFalse(keys.release(second, session))
            self.assertTrue(session.listening)
            self.assertTrue(keys.release(first, session))
            self.assertFalse(session.listening)
            self.assertTrue(keys.press(second, session))


class EngineTest(unittest.TestCase):
    def setUp(self):
        _SOUND.names = [_HEADSET]
        _SOUND.RawInputStream.reset_mock()
        # Other tests may have loaded the real one.
        pretend = mock.patch.dict(Microphone.start_recording.__globals__, sd=_SOUND)
        pretend.start()
        self.addCleanup(pretend.stop)
        self.status, self.recordings = mock.Mock(), []
        self.engine = _Engine(self.status, Microphone(AudioSystem("test")), mock.Mock(), mock.Mock(), mock.Mock(),
                              mock.Mock(), mock.Mock())
        self.engine._session = self.session = _Session(self.record)
        self.engine._watch = mock.Mock()
        self.engine._ready_text = "Ready"
        chosen = mock.patch.object(engine, "keyboard_key", return_value="F9")
        chosen.start()
        self.addCleanup(chosen.stop)
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        folder = mock.patch.object(consent.settings, "config_dir", return_value=Path(home.name))
        folder.start()
        self.addCleanup(folder.stop)
        self.agree(_HEADSET)

    def agree(self, name):
        with self.assertRaises(consent.NewMicrophone):
            consent.check(consent.Microphone(name, name))

    def record(self):
        recording = self.engine._record()
        if recording:
            self.recordings.append(recording)
            self.addCleanup(recording.abort)
        return recording

    def opened(self):
        """The name of each microphone that was opened."""
        return [_SOUND.names[call.kwargs["device"]] for call in _SOUND.RawInputStream.call_args_list]

    def test_only_the_talk_and_cancel_keys_are_logged(self):
        _SOUND.names = [_AU05, _HEADSET]
        with self.assertLogs("natterpad.desktop.engine", "INFO") as logs:
            for action in (Action.PRESS, Action.STILL_HELD, Action.RELEASE, Action.CANCEL, Action.CANCEL_RELEASE,
                           Action.KEYBOARD_PRESS, Action.KEYBOARD_RELEASE):
                self.engine._act(action)
        self.assertEqual(logs.output, [
            "INFO:natterpad.desktop.engine:talk key down",
            "INFO:natterpad.desktop.engine:talk key up",
            "INFO:natterpad.desktop.engine:cancel key down",
            "INFO:natterpad.desktop.engine:cancel key up",
            "INFO:natterpad.desktop.engine:keyboard talk key down",
            "INFO:natterpad.desktop.engine:keyboard talk key up",
        ])
        logged = "".join(logs.output)
        for leaked in ("A", "F13", "F14", "0x41", "OTHER", "STILL_HELD"):
            self.assertNotIn(leaked, logged)

    def test_the_keypad_key_opens_nothing_without_the_au05(self):
        with self.assertLogs("natterpad.desktop.microphone", "WARNING"):
            self.engine._act(Action.PRESS)
        self.assertEqual(self.opened(), [])
        self.assertIn("AU05 microphone not available", self.status.show.call_args.args)

    def test_each_key_opens_its_own_microphone(self):
        _SOUND.names = [_AU05, _HEADSET]
        with self.assertLogs("natterpad.desktop.microphone", "INFO") as logs:
            for action in (Action.PRESS, Action.RELEASE, Action.KEYBOARD_PRESS, Action.KEYBOARD_RELEASE):
                self.engine._act(action)
        self.assertEqual(self.opened(), [_AU05, _HEADSET])
        self.assertNotIn(_HEADSET, "".join(logs.output), "it can hold somebody's name")
        shown = [call.args[1] for call in self.status.show.call_args_list]
        self.assertEqual(list(dict.fromkeys(shown)), ["Listening", f"Listening: {_HEADSET}"])
        self.assertEqual([recording.keypad for recording in self.recordings], [True, False])
        self.recordings.append(self.engine._microphone.start_other_recording())
        self.addCleanup(self.recordings[-1].abort)
        self.assertEqual(self.recordings[-1]._limit.interval, OTHER_MAX_RECORDING_SECONDS)

    def test_the_chosen_microphone_or_none(self):
        _SOUND.names = [_HEADSET, "Yeti"]
        self.engine._act(Action.LOOK)
        self.assertEqual([there.name for there in microphones.present()], [_HEADSET, "Yeti"])
        consent.choose(consent.Microphone("Yeti", "Yeti"))
        with self.assertLogs("natterpad.desktop.microphone", "INFO"):
            self.engine._act(Action.KEYBOARD_PRESS)
            self.engine._act(Action.KEYBOARD_RELEASE)
        self.assertEqual(self.opened(), ["Yeti"])
        _SOUND.names = [_HEADSET]
        self.engine._act(Action.KEYBOARD_PRESS)
        _SOUND.RawInputStream.assert_called_once()
        self.assertIn("Yeti is not connected", self.status.tell.call_args.args[0])

    def test_the_page_asks_the_thread_that_records(self):
        """PortAudio must not be used on another one."""
        microphones.look()
        self.assertIs(self.engine._actions.get_nowait(), Action.LOOK)
        self.session.listening = self.session.busy = True
        with mock.patch.object(self.engine._microphone, "prepare") as prepare:
            self.engine._act(Action.LOOK)
        prepare.assert_not_called()

    def test_a_very_long_name_still_fits_the_icon(self):
        _SOUND.names = ["Headset " * 40]
        self.agree(_SOUND.names[0])
        with self.assertLogs("natterpad.desktop.microphone", "INFO"):
            self.engine._act(Action.KEYBOARD_PRESS)
        self.assertLess(len("Natterpad: " + self.status.show.call_args.args[1]), 128, "all that Windows has room for")

    def test_a_new_default_microphone_is_noticed(self):
        with self.assertLogs("natterpad.desktop.microphone", "INFO"):
            _SOUND._initialize.side_effect = lambda: _SOUND.names.append("New headset")
            self.addCleanup(setattr, _SOUND._initialize, "side_effect", None)
            self.engine._act(Action.KEYBOARD_PRESS)
            self.assertEqual(self.opened(), [])
            new = "Now using New headset. Hold again to talk."
            self.status.tell.assert_called_once_with(new)
            self.assertIn(new, self.status.show.call_args.args)
            _SOUND._initialize.side_effect = None
            self.engine._act(Action.KEYBOARD_PRESS)
        self.assertEqual(self.opened(), ["New headset"])

    def test_a_quick_press_leaves_the_end_of_the_last_phrase(self):
        _SOUND.names = [_AU05, _HEADSET]
        still_open = []
        _SOUND._terminate.side_effect = lambda: still_open.extend(
            recording for recording in self.recordings if not recording._source.closed.is_set())
        self.addCleanup(setattr, _SOUND._terminate, "side_effect", None)
        with self.assertLogs("natterpad.desktop.microphone", "INFO"):
            for press, release in ((Action.PRESS, Action.RELEASE), *[(Action.KEYBOARD_PRESS, Action.KEYBOARD_RELEASE)] * 2):
                self.engine._act(press)
                self.engine._act(release)
        self.assertEqual(self.opened(), [_AU05, _HEADSET, _HEADSET])
        self.assertEqual(still_open, [])

    def test_unplugging_never_changes_the_microphone(self):
        _SOUND.names = [_AU05, _HEADSET]
        with self.assertLogs("natterpad.desktop", "INFO"):
            self.engine._act(Action.PRESS)
            _SOUND.names = [_HEADSET]
            with mock.patch.object(self.engine._microphone, "silent", return_value=True):
                self.engine._check_recording()
        self.assertFalse(self.session.listening, "the phrase has ended")
        self.assertEqual(_SOUND.RawInputStream.call_count, 1)

    def test_turning_the_key_off_ends_its_recording_at_once(self):
        with self.assertLogs("natterpad.desktop", "INFO"):
            self.engine._act(Action.KEYBOARD_PRESS)
            for chosen, listening in (("F9", True), ("none", False)):
                with mock.patch.object(engine, "keyboard_key", return_value=chosen):
                    self.assertFalse(self.engine._try_keys(), "it is tried again after the phrase")
                while True:
                    try:
                        self.engine._act(self.engine._actions.get_nowait())
                    except queue.Empty:
                        break
                self.assertEqual(self.session.listening, listening)

    def test_a_key_that_was_turned_off_opens_nothing_even_if_it_still_arrives(self):
        for busy in (False, True):  # an earlier phrase keeps the old keys, and so does a key that can't be changed
            self.session.busy = busy
            with self.subTest(busy), mock.patch.object(engine, "keyboard_key", return_value="none"), \
                    self.assertLogs("natterpad.desktop.engine", "INFO"):
                self.engine._act(Action.KEYBOARD_PRESS)
                self.assertFalse(self.session.listening)
        self.assertEqual(self.opened(), [])

    def ask(self, key="none"):
        """Start as somebody new, and return the microphone they are asked about."""
        consent.microphone_file().unlink(missing_ok=True)
        self.status.ask.reset_mock()
        with mock.patch.object(engine, "keyboard_key", return_value=key), \
                mock.patch.object(consent, "_used_before", return_value=False):
            self.engine._ask_once()
        self.assertEqual(self.status.ask.called, bool(consent.offered()))
        return consent.offered()

    def test_only_somebody_without_a_keypad_is_asked(self):
        self.assertEqual(self.ask(), (_HEADSET, _HEADSET))
        _SOUND.names = [_AU05, _HEADSET]
        self.assertIsNone(self.ask())
        _SOUND.names = ["Stereo Mix"]
        self.assertIsNone(self.ask())
        self.assertEqual(self.opened(), [])

    def test_what_the_speakers_play_is_never_the_microphone(self):
        for name in ("Stereo Mix (Realtek)", "Stereomix", "Mixage stéréo", "What U Hear", "CABLE Output (VB-Audio)",
                     "BlackHole 2ch", "Speakers [Loopback]"):
            _SOUND.names = [name]
            with self.subTest(name), self.assertLogs("natterpad.desktop.microphone", "WARNING"):
                self.engine._act(Action.KEYBOARD_PRESS)
                self.assertEqual(self.opened(), [])


class AwayTest(unittest.TestCase):
    def test_a_locked_screen_or_another_user(self):
        quartz = mock.Mock()
        with mock.patch.dict(sys.modules, Quartz=quartz):
            from natterpad.macos.away import is_away
        for session, away in ((None, False), ({}, False), ({"kCGSSessionOnConsoleKey": True}, False),
                              ({"kCGSSessionOnConsoleKey": False}, True), ({"CGSSessionScreenIsLocked": True}, True)):
            quartz.CGSessionCopyCurrentDictionary.return_value = session
            with mock.patch.dict(is_away.__globals__, Quartz=quartz):
                self.assertEqual(is_away(), away, session)


if __name__ == "__main__":
    unittest.main()
