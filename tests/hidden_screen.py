"""An X screen that nobody sees, for the tests of real windows. Needs Xvfb, and GTK for the system Python."""
import ctypes
import os
import shutil
import subprocess
import sys
import time
import unittest

SYSTEM_PYTHON = "/usr/bin/python3"
_MAP_STATE, _VIEWABLE = 23, 2


def skip_without(gtk_version):
    if sys.platform != "linux" or not shutil.which("Xvfb"):
        raise unittest.SkipTest("needs Linux and Xvfb")
    if subprocess.run([SYSTEM_PYTHON, "-Ic", f"import gi; gi.require_version('Gtk', '{gtk_version}')"],
                      stderr=subprocess.DEVNULL).returncode:
        raise unittest.SkipTest("needs GTK for the system Python")


class Screen:
    """Finds our window among those of the display."""

    def __init__(self, test, width, height):
        answer, number = os.pipe()
        server = subprocess.Popen(["Xvfb", "-displayfd", str(number), "-screen", "0", f"{width}x{height}x24"],
                                  pass_fds=[number], stderr=subprocess.DEVNULL)
        test.addCleanup(server.wait)
        test.addCleanup(server.terminate)
        os.close(number)
        with os.fdopen(answer) as file:
            self.name = f":{file.readline().strip()}"
        self._x11 = ctypes.CDLL("libX11.so.6")
        self._x11.XOpenDisplay.restype = ctypes.c_void_p
        self._x11.XDefaultRootWindow.restype = ctypes.c_ulong
        self._display = ctypes.c_void_p(self._x11.XOpenDisplay(self.name.encode()))
        self._root = ctypes.c_ulong(self._x11.XDefaultRootWindow(self._display))
        test.addCleanup(self._x11.XCloseDisplay, self._display)
        self._others = self._windows()

    def window(self):
        """(x, y, width, height), or None if it is not showing."""
        for window in self._windows() - self._others:
            attributes = (ctypes.c_int * 64)()  # XWindowAttributes: first the place and size, and later map_state
            if self._x11.XGetWindowAttributes(self._display, ctypes.c_ulong(window), attributes) \
                    and attributes[2] > 300 and attributes[_MAP_STATE] == _VIEWABLE:
                return tuple(attributes[:4])
        return None

    def _windows(self):
        root, parent, count = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_uint()
        windows = ctypes.POINTER(ctypes.c_ulong)()
        self._x11.XQueryTree(self._display, self._root, ctypes.byref(root), ctypes.byref(parent),
                             ctypes.byref(windows), ctypes.byref(count))
        return set(windows[:count.value])

    def wait_for_window(self, seconds=20):
        deadline = time.monotonic() + seconds
        while not (place := self.window()) and time.monotonic() < deadline:
            time.sleep(0.05)
        return place
