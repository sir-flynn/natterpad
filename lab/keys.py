import json, subprocess, sys, time, ctypes
import Quartz as Q, ApplicationServices as A
print("trusted",A.AXIsProcessTrusted(),"listen",Q.CGPreflightListenEventAccess(),"post",Q.CGPreflightPostEventAccess())
C=ctypes.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")
src=Q.CGEventSourceCreate(Q.kCGEventSourceStateHIDSystemState)
def key(code,down,where=Q.kCGHIDEventTap,flags=None,text=None,ud=0):
    e=Q.CGEventCreateKeyboardEvent(src,code,down)
    if flags is not None: Q.CGEventSetFlags(e,flags)
    if text: Q.CGEventKeyboardSetUnicodeString(e,len(text),text)
    Q.CGEventSetIntegerValueField(e,Q.kCGEventSourceUserData,ud)
    Q.CGEventPost(where,e)
def hide(): return subprocess.run(["defaults","read","com.apple.dock","autohide"],capture_output=True,text=True).stdout.strip()
box=subprocess.Popen([sys.executable,"tests/mac_text_box.py"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
def ask(c,wait=.5):
    time.sleep(wait); box.stdin.write(c+"\n"); box.stdin.flush(); return json.loads(box.stdout.readline())
print(ask("focus first",3)); time.sleep(1)
e=Q.CGEventCreateKeyboardEvent(src,107,True); print("F14 default flags",hex(Q.CGEventGetFlags(e)))
print("== who wins F14: a system shortcut (Dock hiding moved to F14), or us?")
for mode in("none","tap-hid","tap-session","carbon","carbon-excl"):
    w=subprocess.Popen([sys.executable,"lab/watch.py",mode,"4"]); time.sleep(2); before=hide()
    key(107,True); time.sleep(.1); st=[Q.CGEventSourceKeyState(s,107) for s in(0,1)]; key(107,False); time.sleep(.7); w.wait(); time.sleep(.5)
    print(mode,"dock",before,"->",hide(),"keystate while down comb/hid",st,"box",ask("read")["first"]!="")
print("== secure input")
ask("focus secret"); time.sleep(1); print("secure?",C.IsSecureEventInputEnabled()&1)
for mode in("listen","tap-hid","carbon"):
    w=subprocess.Popen([sys.executable,"lab/watch.py",mode,"4"]); time.sleep(2)
    key(105,True); time.sleep(.2); key(105,False); key(0,True); key(0,False); w.wait()
print(ask("focus first"))
w=subprocess.Popen([sys.executable,"lab/watch.py","carbon","5"]); time.sleep(2)
key(105,True); time.sleep(.3); ask("focus secret"); time.sleep(.5); print("secure?",C.IsSecureEventInputEnabled()&1); key(105,False); w.wait()
ask("focus first")
print("== counters")
for st,n in((0,"comb"),(1,"hid")):
    a=Q.CGEventSourceCounterForEventType(st,10); key(0,True);key(0,False); time.sleep(.2); b=Q.CGEventSourceCounterForEventType(st,10)
    key(0,True,Q.kCGSessionEventTap);key(0,False,Q.kCGSessionEventTap); time.sleep(.2); print(n,"hid post",b-a,"session post",Q.CGEventSourceCounterForEventType(st,10)-b)
print("== typing"); before=ask("read")["first"]
priv=Q.CGEventSourceCreate(Q.kCGEventSourceStatePrivate)
def typ(t,d,size=1):
    for i in range(0,len(t),size):
        c=t[i:i+size]
        for down in(True,False):
            e=Q.CGEventCreateKeyboardEvent(priv,0,down); Q.CGEventSetFlags(e,0); Q.CGEventKeyboardSetUnicodeString(e,len(c),c); Q.CGEventPost(Q.kCGSessionEventTap,e)
        if d: time.sleep(d)
def back(n,flags=0):
    for _ in range(n):
        for down in(True,False):
            e=Q.CGEventCreateKeyboardEvent(priv,51,down); Q.CGEventSetFlags(e,flags); Q.CGEventPost(Q.kCGSessionEventTap,e)
back(len(before)); print("cleared",repr(ask("read")["first"]))
for d,size in((0,1),(.001,1),(0,20)):
    t=" ".join(f"word{i}" for i in range(300)); s=time.time(); typ(t,d,size); s=time.time()-s; got=ask("read",3)["first"]; print("delay",d,"size",size,"ok",got==t,len(got),len(t),f"{s:.2f}s"); back(len(got)); print(" cleared",repr(ask("read",2)["first"][:50]))
typ("Café costs £5, it's \"ok\" ½ 한 ﬁ @home",0); print(ask("read")); back(5); print(ask("read")); back(1,Q.kCGEventFlagMaskAlternate); print("opt-del",ask("read"))
print("== AX"); 
s=A.AXUIElementCreateSystemWide(); A.AXUIElementSetMessagingTimeout(s,.25)
for _ in range(2):
    t=time.time(); err,appel=A.AXUIElementCopyAttributeValue(s,"AXFocusedApplication",None); t1=time.time()
    if appel is None: from AppKit import NSWorkspace; print("no sys focus",err); appel=A.AXUIElementCreateApplication(box.pid)
    err2,w1=A.AXUIElementCopyAttributeValue(appel,"AXFocusedWindow",None); print(err,err2,w1,f"{1000*(t1-t):.1f} {1000*(time.time()-t1):.1f}ms",A.AXUIElementGetPid(appel,None),box.pid)
err,w1b=A.AXUIElementCopyAttributeValue(appel,"AXFocusedWindow",None); ask("focus second"); time.sleep(.5); err,w2=A.AXUIElementCopyAttributeValue(appel,"AXFocusedWindow",None)
print("same",w1==w1b,"hash",hash(w1)==hash(w1b),"differs",w1!=w2)
print("at position",A.AXUIElementCopyElementAtPosition(s,600.0,600.0,None))
box.stdin.close(); box.wait()
