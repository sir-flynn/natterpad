import sys,time,wave,numpy as np,os,subprocess
from faster_whisper import WhisperModel
def sysctl(n): return subprocess.run(["sysctl","-n",n],capture_output=True,text=True).stdout.strip()
print({n:sysctl(n) for n in("machdep.cpu.brand_string","hw.ncpu","hw.nperflevels","hw.perflevel0.physicalcpu","hw.perflevel1.physicalcpu")})
f=wave.open(sys.argv[1]); a=np.frombuffer(f.readframes(f.getnframes()),np.int16).astype(np.float32)/32768
print("audio",len(a)/16000)
for name in("tiny.en","base.en","small.en","Systran/faster-distil-whisper-small.en","dropbox-dash/faster-whisper-large-v3-turbo"):
    for c in("int8","float32"):
        for th in (3,4):
            m=WhisperModel(name,device="cpu",compute_type=c,cpu_threads=th); out=[]
            for _ in range(2):
                for secs,beam in((2.0,1),(len(a)/16000,5)):
                    t=time.time(); seg,_i=m.transcribe(a[:int(secs*16000)],language="en",vad_filter=True,beam_size=beam,word_timestamps=True,temperature=0.0); txt="".join(s.text for s in seg); out.append(round(time.time()-t,2))
            print(name,c,th,"2s live/review, cold then warm",out,txt[:60],flush=True)
            if "turbo" in name and th==3: break
