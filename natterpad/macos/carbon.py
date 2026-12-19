"""The few Carbon calls Natterpad needs, with their types. PyObjC does not cover them."""
import ctypes

_carbon = ctypes.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")

KEYBOARD_EVENTS = int.from_bytes(b"keyb")
HOT_KEY_PRESSED = 5
HOT_KEY_RELEASED = 6
DIRECT_OBJECT = int.from_bytes(b"----")
TYPE_HOT_KEY_ID = int.from_bytes(b"hkid")
EXCLUSIVE = 1  # our key comes before a macOS shortcut that uses the same one

EventHandler = ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)


class EventTypeSpec(ctypes.Structure):
    _fields_ = [("event_class", ctypes.c_uint32), ("kind", ctypes.c_uint32)]


class HotKeyID(ctypes.Structure):
    _fields_ = [("signature", ctypes.c_uint32), ("id", ctypes.c_uint32)]


def _declare(name: str, result, *arguments):
    function = getattr(_carbon, name)
    function.restype = result
    function.argtypes = arguments
    return function


get_event_dispatcher_target = _declare("GetEventDispatcherTarget", ctypes.c_void_p)
get_event_kind = _declare("GetEventKind", ctypes.c_uint32, ctypes.c_void_p)
get_event_parameter = _declare(
    "GetEventParameter", ctypes.c_int32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
    ctypes.c_ulong, ctypes.c_void_p, ctypes.c_void_p)
install_event_handler = _declare(
    "InstallEventHandler", ctypes.c_int32, ctypes.c_void_p, EventHandler, ctypes.c_ulong,
    ctypes.POINTER(EventTypeSpec), ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))
remove_event_handler = _declare("RemoveEventHandler", ctypes.c_int32, ctypes.c_void_p)
register_event_hot_key = _declare(
    "RegisterEventHotKey", ctypes.c_int32, ctypes.c_uint32, ctypes.c_uint32, HotKeyID, ctypes.c_void_p,
    ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p))
unregister_event_hot_key = _declare("UnregisterEventHotKey", ctypes.c_int32, ctypes.c_void_p)
is_secure_event_input_enabled = _declare("IsSecureEventInputEnabled", ctypes.c_bool)
