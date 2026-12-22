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
_CLIENT_MESSAGE = 33


class _ClientMessage(ctypes.Structure):  # an XEvent, which is as large as 24 longs
    _fields_ = [("kind", ctypes.c_int), ("serial", ctypes.c_ulong), ("sent", ctypes.c_int),
                ("display", ctypes.c_void_p), ("window", ctypes.c_ulong), ("message", ctypes.c_ulong),
                ("format", ctypes.c_int), ("data", ctypes.c_long * 17)]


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
        self._x11.XDefaultRootWindow.restype = self._x11.XInternAtom.restype = ctypes.c_ulong
        self._display = ctypes.c_void_p(self._x11.XOpenDisplay(self.name.encode()))
        self._root = ctypes.c_ulong(self._x11.XDefaultRootWindow(self._display))
        test.addCleanup(self._x11.XCloseDisplay, self._display)
        self._others = self._windows()

    def window(self):
        """(x, y, width, height), or None if it is not showing."""
        return self._find()[1]

    def _find(self):
        """Our window, and where it is."""
        for window in self._windows() - self._others:
            attributes = (ctypes.c_int * 64)()  # XWindowAttributes: first the place and size, and later map_state
            if self._x11.XGetWindowAttributes(self._display, ctypes.c_ulong(window), attributes) \
                    and attributes[2] > 300 and attributes[_MAP_STATE] == _VIEWABLE:
                return window, tuple(attributes[:4])
        return None, None

    def point(self, x, y):
        """Moves the mouse pointer there."""
        self._x11.XWarpPointer(self._display, ctypes.c_ulong(0), self._root, 0, 0, 0, 0, int(x), int(y))
        self._x11.XSync(self._display, False)

    def click(self):
        """With the left button, where the pointer is."""
        tester = ctypes.CDLL("libXtst.so.6")
        for down in (1, 0):
            tester.XTestFakeButtonEvent(self._display, 1, down, ctypes.c_ulong(0))
        self._x11.XSync(self._display, False)

    def press(self, *keys):
        """Each is a digit, "Return" or "Escape"."""
        tester = ctypes.CDLL("libXtst.so.6")
        self._x11.XStringToKeysym.restype = ctypes.c_ulong
        for key in keys:
            code = self._x11.XKeysymToKeycode(self._display, ctypes.c_ulong(self._x11.XStringToKeysym(key.encode())))
            for down in (1, 0):
                tester.XTestFakeKeyEvent(self._display, code, down, ctypes.c_ulong(0))
        self._x11.XSync(self._display, False)

    def close_window(self):
        """Asks our window to close, like the button in its title bar does."""
        window = self._find()[0]
        event = _ClientMessage(kind=_CLIENT_MESSAGE, window=window, message=self._atom(b"WM_PROTOCOLS"), format=32)
        event.data[0] = self._atom(b"WM_DELETE_WINDOW")
        self._x11.XSendEvent(self._display, ctypes.c_ulong(window), False, 0, ctypes.byref(event))
        self._x11.XSync(self._display, False)

    def _atom(self, name):
        return self._x11.XInternAtom(self._display, name, False)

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
