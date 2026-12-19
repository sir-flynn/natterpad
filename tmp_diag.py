import sounddevice as sd
print(sd.get_portaudio_version()); print(sd.query_hostapis()); print(sd.query_devices())
for d in sd.query_devices():
    if d["max_input_channels"]<1: continue
    for rate,ch,ex in ((16000,1,sd.WasapiSettings(auto_convert=True)),(16000,1,None),(int(d["default_samplerate"]),d["max_input_channels"],None)):
        try:
            s=sd.RawInputStream(device=d["index"],samplerate=rate,channels=ch,dtype="int16",extra_settings=ex,callback=lambda *a:None); s.start(); s.close(); print(d["name"],d["hostapi"],rate,ch,bool(ex),"OK")
        except Exception as e: print(d["name"],d["hostapi"],rate,ch,bool(ex),repr(e))
