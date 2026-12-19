"""Windows captures with WASAPI, which converts the audio to what we ask for."""
import sounddevice as sd

from ..desktop.microphone import AudioSystem

WASAPI = AudioSystem("Windows WASAPI", sd.WasapiSettings(auto_convert=True))
