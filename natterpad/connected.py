"""Whether the keypad's dongle is plugged in, as each system can tell."""
import sys

if sys.platform == "win32":
    from .windows.keypad_link import is_connected
elif sys.platform == "darwin":
    from .macos.connected import is_connected
else:
    from .linux.keypad_link import is_connected

__all__ = ("is_connected",)
