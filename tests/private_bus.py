"""A D-Bus of its own for a test. Never meets the user's desktop."""
import subprocess
import tempfile
import unittest

# Unlike the usual bus, it can't start programs. Those would share the user's runtime folder: the accessibility
# service removes the socket of the real one there when it ends, and then no app can ask what is focused any more.
_RULES = """<busconfig><type>session</type><listen>unix:tmpdir=/tmp</listen><policy context="default">
<allow send_destination="*" eavesdrop="true"/><allow eavesdrop="true"/><allow own="*"/></policy></busconfig>"""


def start_bus(test: unittest.TestCase) -> str:
    """Returns its address. It ends with the test."""
    rules = tempfile.NamedTemporaryFile("w", suffix=".conf")
    test.addCleanup(rules.close)
    rules.write(_RULES)
    rules.flush()
    daemon = subprocess.Popen(["dbus-daemon", f"--config-file={rules.name}", "--nofork", "--print-address"],
                              text=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    test.addCleanup(daemon.communicate)
    test.addCleanup(daemon.terminate)
    return daemon.stdout.readline().strip()
