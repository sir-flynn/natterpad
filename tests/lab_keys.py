import Quartz
from tests.mac_desktop import TextBoxes, press, pump
from vibekey.macos.focus import MacFocus
from vibekey.macos.key_codes import CODES, TAB
from vibekey.macos.typer import Typer

boxes = TextBoxes(); pump(2); boxes.focus("first")
def state(name):
    print("tap", name, hex(Quartz.CGEventSourceFlagsState(Quartz.kCGEventSourceStateHIDSystemState)),
          repr(boxes.read()["first"]), flush=True)
def a(flags):
    press(0, True, flags); press(0, False, flags); pump(0.4); state(f"a flags={flags}")
a(None)
for name, code, flags in (("F18", CODES["F18"], None), ("F18 with 0", CODES["F18"], 0), ("cmd tab up", TAB, Quartz.kCGEventFlagMaskCommand)):
    press(code, True, flags) if name != "cmd tab up" else None
    press(code, False, flags); pump(0.4); state(name)
    Typer(MacFocus()).type("T"); pump(0.4); state("our typing")
    a(None); boxes.focus("first"); a(0); a(None)
boxes.close()
