"""Whether the keypad's dongle is plugged in. Only its microphone shows that, as the Mac app can't use the rest yet."""
import re

from AVFoundation import AVCaptureDevice, AVMediaTypeAudio

from ..desktop.devices import MICROPHONE


def is_connected() -> bool:
    return any(re.search(MICROPHONE, device.localizedName())
               for device in AVCaptureDevice.devicesWithMediaType_(AVMediaTypeAudio))
