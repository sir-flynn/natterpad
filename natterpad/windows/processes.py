"""Which programs are running."""
import ctypes

from .winapi import INVALID_HANDLE_VALUE, PROCESSENTRY32W, TH32CS_SNAPPROCESS, kernel32


def is_running(part: str) -> bool:
    """True if the file of any program has this in its name, in small letters. Takes a few milliseconds."""
    snapshot = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snapshot in (None, INVALID_HANDLE_VALUE):
        return False
    try:
        entry = PROCESSENTRY32W(dwSize=ctypes.sizeof(PROCESSENTRY32W))
        more = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            if part in entry.szExeFile.lower():
                return True
            more = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
        return False
    finally:
        kernel32.CloseHandle(snapshot)
