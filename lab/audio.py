import sys,time,numpy as np,sounddevice as sd, CoreAudio, AVFoundation as AV
print("mic auth",AV.AVCaptureDevice.authorizationStatusForMediaType_(AV.AVMediaTypeAudio))
print(sd.query_devices())
import ctypes,objc
from Foundation import NSDictionary
ca=ctypes.CDLL("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")
d=NSDictionary.dictionaryWithDictionary_({"uid":"vibekey-test","name":"AU05","subdevices":[{"uid":"BlackHole2ch_UID"}],"master":"BlackHole2ch_UID","private":0})
out=ctypes.c_uint32(); ca.AudioHardwareCreateAggregateDevice.argtypes=[ctypes.c_void_p,ctypes.c_void_p]
print("create",ca.AudioHardwareCreateAggregateDevice(objc.pyobjc_id(d),ctypes.byref(out)),out.value)
time.sleep(2)
t=time.time(); sd._terminate(); sd._initialize(); print("refresh",time.time()-t); devs=sd.query_devices(); print(devs, sd.query_hostapis())
idx=next((x["index"] for x in devs if x["name"]=="AU05"),None)
bh=next(x["index"] for x in devs if "BlackHole" in x["name"])
tone=.5*np.sin(2*np.pi*440*np.arange(48000*4)/48000).astype(np.float32); sd.play(np.column_stack([tone,tone]),48000,device=bh)
buf=[]; first=[]
def cb(data,*_): 
    if not first: first.append(time.time())
    buf.append(bytes(data))
t=time.time(); st=sd.RawInputStream(device=idx,samplerate=16000,channels=1,dtype="int16",latency=.1,callback=cb); st.start(); print("open",time.time()-t)
time.sleep(2); t=time.time(); st.close(); print("close",time.time()-t,"first",first and first[0]-t)
x=np.frombuffer(b"".join(buf),np.int16); print(len(x)/16000,"peak",abs(x).max() if len(x) else None,"freq",np.abs(np.fft.rfft(x[8000:24000])).argmax() if len(x)>24000 else None, "blocks",len(buf))
