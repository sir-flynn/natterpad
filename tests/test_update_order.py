"""Updates are looked for even if dictation can't start, so that a broken version can be replaced."""
import importlib
import sys
import unittest
from unittest import mock

_PARTS = {"win32": ("natterpad.windows.app", "Tray", "WindowsEngine"),
          "darwin": ("natterpad.macos.app", "MenuBar", "MacEngine")}


@unittest.skipUnless(sys.platform in _PARTS, "Windows and Mac")
class OrderTest(unittest.TestCase):
    def test_updates_start_before_the_engine(self):
        name, menu, engine = _PARTS[sys.platform]
        module = importlib.import_module(name)
        steps = []
        with mock.patch.object(module, menu) as icon, mock.patch.object(module, engine) as dictation, \
                mock.patch.object(module.Updates, "start", lambda _self: steps.append("updates")):
            icon.return_value.run.side_effect = lambda on_ready: on_ready()
            dictation.return_value.run.side_effect = lambda: steps.append("engine")
            module.App().run()
        self.assertEqual(steps, ["updates", "engine"])


if __name__ == "__main__":
    unittest.main()
