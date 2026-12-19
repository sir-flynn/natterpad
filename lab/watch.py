"""usage: watch.py MODE SECONDS; prints events"""
import ctypes, ctypes.util, sys, time
import Quartz as Q
from AppKit import NSApplication
from PyObjCTools import AppHelper
mode=sys.argv[1]; secs=float(sys.argv[2])
app=NSApplication.sharedApplication(); app.setActivationPolicy_(1)
t0=time.monotonic()
def say(*a): print(f"  [{mode}] {time.monotonic()-t0:.2f}",*a,flush=True)
keep=[]
if mode.startswith("tap") or mode=="listen":
    where=Q.kCGHIDEventTap if "hid" in mode else Q.kCGSessionEventTap
    opt=Q.kCGEventTapOptionListenOnly if mode=="listen" else Q.kCGEventTapOptionDefault
    def cb(p,t,e,r):
        if t in (Q.kCGEventTapDisabledByTimeout,Q.kCGEventTapDisabledByUserInput): say("DISABLED",t); return e
        k=Q.CGEventGetIntegerValueField(e,Q.kCGKeyboardEventKeycode)
        say({10:"down",11:"up"}.get(t,t),k,"flags",hex(Q.CGEventGetFlags(e)),"ud",Q.CGEventGetIntegerValueField(e,Q.kCGEventSourceUserData),"rep",Q.CGEventGetIntegerValueField(e,Q.kCGKeyboardEventAutorepeat))
        return None if k in(105,107) else e
    tap=Q.CGEventTapCreate(where,Q.kCGHeadInsertEventTap,opt,Q.CGEventMaskBit(10)|Q.CGEventMaskBit(11),cb,None)
    say("tap",bool(tap))
    if tap:
        s=Q.CFMachPortCreateRunLoopSource(None,tap,0); Q.CFRunLoopAddSource(Q.CFRunLoopGetCurrent(),s,Q.kCFRunLoopCommonModes); keep+=[tap,s,cb]
if mode.startswith("carbon"):
    C=ctypes.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")
    class ID(ctypes.Structure): _fields_=[("sig",ctypes.c_uint32),("id",ctypes.c_uint32)]
    class ET(ctypes.Structure): _fields_=[("c",ctypes.c_uint32),("k",ctypes.c_uint32)]
    H=ctypes.CFUNCTYPE(ctypes.c_int32,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p)
    C.GetEventDispatcherTarget.restype=ctypes.c_void_p
    C.GetEventKind.argtypes=[ctypes.c_void_p]; C.GetEventKind.restype=ctypes.c_uint32
    C.GetEventParameter.argtypes=[ctypes.c_void_p,ctypes.c_uint32,ctypes.c_uint32,ctypes.c_void_p,ctypes.c_ulong,ctypes.c_void_p,ctypes.c_void_p]
    C.InstallEventHandler.argtypes=[ctypes.c_void_p,H,ctypes.c_ulong,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p]
    C.RegisterEventHotKey.argtypes=[ctypes.c_uint32,ctypes.c_uint32,ID,ctypes.c_void_p,ctypes.c_uint32,ctypes.c_void_p]
    def h(n,e,u):
        i=ID(); C.GetEventParameter(e,0x2d2d2d2d,0x686b6964,None,ctypes.sizeof(i),None,ctypes.byref(i))
        say({5:"pressed",6:"released"}.get(C.GetEventKind(e)),i.id); return 0
    hh=H(h); keep.append(hh); types=(ET*2)(ET(0x6b657962,5),ET(0x6b657962,6))
    say("install",C.InstallEventHandler(C.GetEventDispatcherTarget(),hh,2,types,None,None))
    for code in(105,107):
        ref=ctypes.c_void_p(); say("register",code,C.RegisterEventHotKey(code,0,ID(0x56424b59,code),C.GetEventDispatcherTarget(),1 if "excl" in mode else 0,ctypes.byref(ref))); keep.append(ref)
AppHelper.callLater(secs,AppHelper.stopEventLoop)
AppHelper.runEventLoop()
