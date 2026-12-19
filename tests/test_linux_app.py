import os
import sys
import tempfile
import unittest
from unittest import mock

if sys.platform == "linux":
    from natterpad.linux.app import claim_instance


@unittest.skipUnless(sys.platform == "linux", "Linux only")
class InstanceTest(unittest.TestCase):
    def test_only_one_copy_runs(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, XDG_RUNTIME_DIR=folder):
            with claim_instance(), self.assertRaises(SystemExit):
                claim_instance()
            claim_instance().close()


if __name__ == "__main__":
    unittest.main()
