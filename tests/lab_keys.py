import Quartz
from tests.mac_desktop import TextBoxes, press, pump
from vibekey.macos.other_keys import OtherKeys

boxes = TextBoxes(); pump(2); boxes.focus("first")
print("hid flags", hex(Quartz.CGEventSourceFlagsState(Quartz.kCGEventSourceStateHIDSystemState)), flush=True)
def go(name):
    for code, letter in ((0, "a"), (11, "b"), (38, "j"), (0, "a")):
        for hold in (0, 0.08):
            for flags in (None, 0):
                press(code, True, flags); pump(hold) if hold else None; press(code, False, flags); pump(0.4)
                print(name, letter, hold, flags, repr(boxes.read()["first"]), flush=True)
go("no tap")
keys = OtherKeys(lambda: None, set()); print(keys.ensure_running()); pump(0.5)
go("tap")
boxes.close()
