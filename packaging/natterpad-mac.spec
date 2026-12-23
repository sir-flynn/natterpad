# Builds dist/Natterpad.app, which build_dmg.sh puts on a disk image.
# Run from the repository root: uv run pyinstaller packaging/natterpad-mac.spec
import sys
import tomllib
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

ROOT = Path(SPECPATH).parent
sys.path[:0] = [str(ROOT), SPECPATH]  # PyInstaller does not look for the app here by itself

from licences import licences  # noqa: E402
from natterpad.desktop.icon import draw_app_icon  # noqa: E402

ICON = ROOT / "build" / "natterpad.icns"
ICON.parent.mkdir(exist_ok=True)
MARGIN = 0.1  # what Apple's own icons leave clear
draw_app_icon(1024, MARGIN).save(ICON, append_images=[draw_app_icon(size, MARGIN) for size in (32, 64, 128, 256, 512)])
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
EXCLUDED = ["tkinter", "natterpad.linux", "natterpad.windows"]

analysis = Analysis(
    [str(ROOT / "natterpad" / "__main__.py")],
    pathex=[str(ROOT)],
    datas=[(str(ROOT / "LICENSE"), "."), (str(ROOT / "LICENSE-spellings"), "."), *collect_data_files("faster_whisper"), *licences()],
    binaries=collect_dynamic_libs("ctranslate2"),
    excludes=EXCLUDED,
)
command = Analysis([str(ROOT / "packaging" / "command.py")], pathex=[str(ROOT)], excludes=EXCLUDED)
exe = EXE(PYZ(analysis.pure), analysis.scripts, exclude_binaries=True, name="Natterpad", console=False, upx=False)
# Mac file names ignore capitals, so it can't be called natterpad.
command_exe = EXE(PYZ(command.pure), command.scripts, exclude_binaries=True, name="natterpad-command",
                  console=True, upx=False)
files = COLLECT(exe, command_exe, analysis.binaries, analysis.datas, command.binaries, command.datas,
                name="Natterpad", upx=False)
BUNDLE(
    files, name="Natterpad.app", icon=str(ICON), version=VERSION,
    bundle_identifier="io.github.sir-flynn.natterpad",
    info_plist={
        "LSUIElement": True,  # a menu bar icon, with no Dock icon
        "LSMinimumSystemVersion": "14.0",  # what ONNX Runtime needs
        "NSMicrophoneUsageDescription":
            "Natterpad listens to the microphone you chose, only while you hold the talk key. "
            "Your voice stays on this Mac.",
    },
)
