"""The few Win32 calls Natterpad needs, with their types."""
import ctypes
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
shcore = ctypes.WinDLL("shcore")
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi")

LRESULT = ctypes.c_ssize_t
ULONG_PTR = ctypes.c_size_t
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

WINEVENTPROC = ctypes.WINFUNCTYPE(None, wintypes.HANDLE, wintypes.DWORD, wintypes.HWND, wintypes.LONG, wintypes.LONG,
                                  wintypes.DWORD, wintypes.DWORD)

WH_KEYBOARD_LL = 13
EVENT_SYSTEM_FOREGROUND = 0x0003
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
WM_NULL = 0x0000
WM_INPUT = 0x00FF
WM_CLOSE = 0x0010
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_SYSKEYUP = 0x0105
WM_TIMER = 0x0113
WM_MOUSEMOVE = 0x0200
WM_MOUSELEAVE = 0x02A3
WM_LBUTTONDOWN = 0x0201
TME_LEAVE = 2
SPI_GETCLIENTAREAANIMATION = 0x1042
LLKHF_INJECTED = 0x10
LLKHF_ALTDOWN = 0x20
TH32CS_SNAPPROCESS = 0x2
OWN_KEYS = 0x4E617474  # marks the keys that Natterpad sends, so that its own hook can tell them apart
GA_ROOT = 2
VK_ESCAPE = 0x1B
VK_BACK, VK_RETURN = 0x08, 0x0D
VK_0 = 0x30
VK_NUMPAD0 = 0x60
VK_LEFT = 0x25
VK_RIGHT = 0x27

THREAD_PRIORITY_TIME_CRITICAL = 15

SMTO_NORMAL = 0
SMTO_ABORTIFHUNG = 2
ERROR_TIMEOUT = 1460

EM_GETSEL = 0x00B0
EM_SETSEL = 0x00B1
EM_REPLACESEL = 0x00C2
ES_READONLY = 0x0800
GWL_STYLE = -16

INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

HWND_MESSAGE = -3  # the parent of a window that only gets messages
RIDEV_REMOVE = 0x0001
RIDEV_INPUTSINK = 0x0100  # also while another program is in front
RID_INPUT = 0x10000003
RIDI_DEVICENAME = 0x20000007
RIM_TYPEKEYBOARD = 1
RI_KEY_BREAK = 1

MB_ICONINFORMATION = 0x40
MB_SETFOREGROUND = 0x10000

EVENT_MODIFY_STATE = 0x0002
WAIT_OBJECT_0 = 0
WAIT_ABANDONED = 0x80
INFINITE = 0xFFFFFFFF
ERROR_FILE_NOT_FOUND = 2

GENERIC_READ = 0x80000000
FILE_SHARE_READ = 1
OPEN_EXISTING = 3
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

SEM_NOGPFAULTERRORBOX = 0x0002

WS_POPUP = 0x80000000
WS_FIXED_WINDOW = 0x00C00000 | 0x00080000 | 0x00020000  # a title bar, with buttons to close and minimise
WS_CHILD = 0x40000000
WS_VISIBLE = 0x10000000
SS_BITMAP = 0x0E
STM_SETIMAGE = 0x0172
IMAGE_BITMAP = 0
IDC_ARROW = 32512
DWMWA_USE_IMMERSIVE_DARK_MODE = 20
# Left out of Alt+Tab, drawn with transparency, and never clicked or focused.
WS_EX_LAYER = 0x00000080 | 0x00080000 | 0x00000020 | 0x08000000
WS_EX_OVERLAY = 0x00000008 | WS_EX_LAYER  # and always on top
SW_HIDE = 0
SW_SHOWNORMAL = 1
SW_SHOWNOACTIVATE = 4
WM_APP = 0x8000
PM_REMOVE = 1
MONITOR_DEFAULTTOPRIMARY = 1
ULW_ALPHA = 2
DPI_PER_MONITOR_AWARE_V2 = -4


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260)]


class RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [("usUsagePage", wintypes.USHORT), ("usUsage", wintypes.USHORT), ("dwFlags", wintypes.DWORD),
                ("hwndTarget", wintypes.HWND)]


class RAWINPUTHEADER(ctypes.Structure):
    _fields_ = [("dwType", wintypes.DWORD), ("dwSize", wintypes.DWORD), ("hDevice", wintypes.HANDLE),
                ("wParam", wintypes.WPARAM)]


class RAWKEYBOARD(ctypes.Structure):
    _fields_ = [("MakeCode", wintypes.USHORT), ("Flags", wintypes.USHORT), ("Reserved", wintypes.USHORT),
                ("VKey", wintypes.USHORT), ("Message", wintypes.UINT), ("ExtraInformation", wintypes.ULONG)]


class RAWINPUT(ctypes.Structure):
    """As a keyboard fills it. A mouse would need more room, and isn't asked for."""
    _fields_ = [("header", RAWINPUTHEADER), ("keyboard", RAWKEYBOARD), ("_room", ctypes.c_ubyte * 16)]


class GUITHREADINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD), ("hwndActive", wintypes.HWND),
                ("hwndFocus", wintypes.HWND), ("hwndCapture", wintypes.HWND), ("hwndMenuOwner", wintypes.HWND),
                ("hwndMoveSize", wintypes.HWND), ("hwndCaret", wintypes.HWND), ("rcCaret", wintypes.RECT)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]


class MONITORINFO(ctypes.Structure):
    _fields_ = (
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    )


class TRACKMOUSEEVENT(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("dwFlags", wintypes.DWORD), ("hwndTrack", wintypes.HWND),
                ("dwHoverTime", wintypes.DWORD)]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", ctypes.c_void_p), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HANDLE),
                ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HANDLE), ("lpszMenuName", wintypes.LPCWSTR),
                ("lpszClassName", wintypes.LPCWSTR)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [("BlendOp", wintypes.BYTE), ("BlendFlags", wintypes.BYTE),
                ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", wintypes.BYTE)]


class _InputUnion(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]  # mi gives the union its full size


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", _InputUnion)]


def _declare(function, result, *arguments) -> None:
    function.restype = result
    function.argtypes = arguments


_declare(user32.SetWindowsHookExW, wintypes.HHOOK, ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD)
_declare(user32.SetWinEventHook, wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.HMODULE, WINEVENTPROC,
         *[wintypes.DWORD] * 3)
_declare(user32.UnhookWindowsHookEx, wintypes.BOOL, wintypes.HHOOK)
_declare(user32.CallNextHookEx, LRESULT, wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
_declare(user32.GetMessageW, ctypes.c_int, ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT)
_declare(user32.PeekMessageW, wintypes.BOOL, ctypes.POINTER(wintypes.MSG), wintypes.HWND, *[wintypes.UINT] * 3)
_declare(user32.SetTimer, ULONG_PTR, wintypes.HWND, ULONG_PTR, wintypes.UINT, ctypes.c_void_p)
_declare(user32.SendInput, wintypes.UINT, wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
_declare(user32.RegisterRawInputDevices, wintypes.BOOL, ctypes.POINTER(RAWINPUTDEVICE), wintypes.UINT, wintypes.UINT)
_declare(user32.GetRawInputData, wintypes.UINT, wintypes.HANDLE, wintypes.UINT, ctypes.c_void_p,
         ctypes.POINTER(wintypes.UINT), wintypes.UINT)
_declare(user32.GetRawInputDeviceInfoW, wintypes.UINT, wintypes.HANDLE, wintypes.UINT, ctypes.c_void_p,
         ctypes.POINTER(wintypes.UINT))
_declare(user32.GetForegroundWindow, wintypes.HWND)
_declare(user32.GetWindowTextW, ctypes.c_int, wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
_declare(user32.GetCursorPos, wintypes.BOOL, ctypes.POINTER(wintypes.POINT))
_declare(user32.WindowFromPoint, wintypes.HWND, wintypes.POINT)
_declare(user32.GetAncestor, wintypes.HWND, wintypes.HWND, wintypes.UINT)
_declare(user32.GetClassNameW, ctypes.c_int, wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
_declare(user32.GetAsyncKeyState, wintypes.SHORT, ctypes.c_int)
_declare(user32.GetKeyState, wintypes.SHORT, ctypes.c_int)
_declare(user32.GetKeyboardLayout, wintypes.HKL, wintypes.DWORD)
_declare(user32.GetWindowThreadProcessId, wintypes.DWORD, wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
_declare(user32.VkKeyScanExW, wintypes.SHORT, wintypes.WCHAR, wintypes.HKL)
_declare(user32.MapVirtualKeyExW, wintypes.UINT, wintypes.UINT, wintypes.UINT, wintypes.HKL)
_declare(user32.ToUnicodeEx, ctypes.c_int, wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_ubyte),
         wintypes.LPWSTR, ctypes.c_int, wintypes.UINT, wintypes.HKL)
_declare(user32.GetWindowLongW, wintypes.LONG, wintypes.HWND, ctypes.c_int)
_declare(user32.GetGUIThreadInfo, wintypes.BOOL, wintypes.DWORD, ctypes.POINTER(GUITHREADINFO))
_declare(user32.SendMessageTimeoutW, LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
         wintypes.UINT, wintypes.UINT, ctypes.c_void_p)
_declare(user32.MessageBoxW, ctypes.c_int, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.UINT)
_declare(kernel32.CreateFileW, wintypes.HANDLE, wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
         wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
_declare(kernel32.OpenProcess, wintypes.HANDLE, wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
_declare(kernel32.CloseHandle, wintypes.BOOL, wintypes.HANDLE)
_declare(kernel32.QueryFullProcessImageNameW, wintypes.BOOL, wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
         ctypes.POINTER(wintypes.DWORD))
_declare(kernel32.CreateToolhelp32Snapshot, wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD)
_declare(kernel32.Process32FirstW, wintypes.BOOL, wintypes.HANDLE, ctypes.c_void_p)
_declare(kernel32.Process32NextW, wintypes.BOOL, wintypes.HANDLE, ctypes.c_void_p)
_declare(kernel32.SetErrorMode, wintypes.UINT, wintypes.UINT)
_declare(kernel32.GetCurrentThread, wintypes.HANDLE)
_declare(kernel32.GetCurrentThreadId, wintypes.DWORD)
_declare(kernel32.SetThreadPriority, wintypes.BOOL, wintypes.HANDLE, ctypes.c_int)
_declare(kernel32.GetModuleHandleW, wintypes.HMODULE, wintypes.LPCWSTR)
_declare(kernel32.GetTickCount, wintypes.DWORD)
_declare(kernel32.CreateMutexW, wintypes.HANDLE, ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
_declare(kernel32.CreateEventW, wintypes.HANDLE, ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR)
_declare(kernel32.OpenEventW, wintypes.HANDLE, wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)
_declare(kernel32.SetEvent, wintypes.BOOL, wintypes.HANDLE)
_declare(kernel32.WaitForSingleObject, wintypes.DWORD, wintypes.HANDLE, wintypes.DWORD)
_declare(user32.CreateWindowExW, wintypes.HWND, wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
         *[ctypes.c_int] * 4, wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p)
_declare(user32.ShowWindow, wintypes.BOOL, wintypes.HWND, ctypes.c_int)
_declare(user32.PostMessageW, wintypes.BOOL, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
_declare(user32.PostThreadMessageW, wintypes.BOOL, wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
_declare(user32.DispatchMessageW, LRESULT, ctypes.POINTER(wintypes.MSG))
_declare(user32.SystemParametersInfoW, wintypes.BOOL, wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT)
_declare(user32.KillTimer, wintypes.BOOL, wintypes.HWND, ULONG_PTR)
_declare(user32.MonitorFromWindow, wintypes.HMONITOR, wintypes.HWND, wintypes.DWORD)
_declare(user32.GetMonitorInfoW, wintypes.BOOL, wintypes.HMONITOR, ctypes.POINTER(MONITORINFO))
_declare(shcore.GetDpiForMonitor, ctypes.c_long, wintypes.HMONITOR, ctypes.c_int, ctypes.POINTER(wintypes.UINT),
         ctypes.POINTER(wintypes.UINT))
_declare(user32.SetThreadDpiAwarenessContext, ctypes.c_void_p, ctypes.c_void_p)
_declare(user32.UpdateLayeredWindow, wintypes.BOOL, wintypes.HWND, wintypes.HDC, ctypes.POINTER(wintypes.POINT),
         ctypes.POINTER(wintypes.SIZE), wintypes.HDC, ctypes.POINTER(wintypes.POINT), wintypes.COLORREF,
         ctypes.POINTER(BLENDFUNCTION), wintypes.DWORD)
_declare(user32.RegisterClassW, wintypes.ATOM, ctypes.POINTER(WNDCLASSW))
_declare(user32.LoadCursorW, wintypes.HANDLE, wintypes.HINSTANCE, ctypes.c_void_p)
_declare(user32.GetWindowRect, wintypes.BOOL, wintypes.HWND, ctypes.POINTER(wintypes.RECT))
_declare(user32.GetClientRect, wintypes.BOOL, wintypes.HWND, ctypes.POINTER(wintypes.RECT))
_declare(user32.MoveWindow, wintypes.BOOL, wintypes.HWND, *[ctypes.c_int] * 4, wintypes.BOOL)
_declare(user32.SendMessageW, LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
_declare(user32.SetWindowTextW, wintypes.BOOL, wintypes.HWND, wintypes.LPCWSTR)
_declare(user32.SetForegroundWindow, wintypes.BOOL, wintypes.HWND)
_declare(user32.TrackMouseEvent, wintypes.BOOL, ctypes.POINTER(TRACKMOUSEEVENT))
_declare(user32.ClientToScreen, wintypes.BOOL, wintypes.HWND, ctypes.POINTER(wintypes.POINT))
_declare(user32.IsWindow, wintypes.BOOL, wintypes.HWND)
_declare(user32.DestroyWindow, wintypes.BOOL, wintypes.HWND)
_declare(user32.TranslateMessage, wintypes.BOOL, ctypes.POINTER(wintypes.MSG))
_declare(shell32.ExtractIconW, wintypes.HANDLE, wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT)
_declare(dwmapi.DwmSetWindowAttribute, ctypes.c_long, wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD)
_declare(gdi32.CreateCompatibleDC, wintypes.HDC, wintypes.HDC)
_declare(gdi32.CreateDIBSection, wintypes.HBITMAP, wintypes.HDC, ctypes.POINTER(BITMAPINFOHEADER), wintypes.UINT,
         ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD)
_declare(gdi32.SelectObject, wintypes.HGDIOBJ, wintypes.HDC, wintypes.HGDIOBJ)
_declare(gdi32.DeleteObject, wintypes.BOOL, wintypes.HGDIOBJ)
_declare(gdi32.DeleteDC, wintypes.BOOL, wintypes.HDC)
