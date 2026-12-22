# Builds dist/Natterpad, the folder that the installer ships.
# Run from the repository root: uv run pyinstaller packaging/natterpad.spec
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

ROOT = Path(SPECPATH).parent
sys.path[:0] = [str(ROOT), SPECPATH]  # PyInstaller does not look for the app here by itself

from licences import licences  # noqa: E402
from natterpad.desktop.icon import draw_app_icon  # noqa: E402
from wizard_images import save_all  # noqa: E402

ICON = ROOT / "build" / "natterpad.ico"
ICON.parent.mkdir(exist_ok=True)
SIZES = (16, 20, 24, 32, 40, 48, 64, 256)
draw_app_icon().save(ICON, sizes=[(size, size) for size in SIZES],
                     append_images=[draw_app_icon(size) for size in SIZES[:-1]])
save_all(ROOT / "build" / "wizard")

analysis = Analysis(
    [str(ROOT / "natterpad" / "__main__.py")],
    pathex=[str(ROOT)],
    datas=[(str(ROOT / "LICENSE"), "."), (str(ROOT / "LICENSE-spellings"), "."), *collect_data_files("faster_whisper"), *licences()],
    binaries=collect_dynamic_libs("ctranslate2"),
    excludes=["tkinter", "natterpad.linux", "natterpad.macos"],
)
command = Analysis([str(ROOT / "packaging" / "command.py")], pathex=[str(ROOT)],
                   excludes=["tkinter", "natterpad.linux", "natterpad.macos"])
command_exe = EXE(
    PYZ(command.pure), command.scripts, exclude_binaries=True, name="NatterpadCommand",
    icon=str(ICON), console=True, upx=False,
)
exe = EXE(
    PYZ(analysis.pure), analysis.scripts, exclude_binaries=True, name="Natterpad",
    icon=str(ICON), console=False, upx=False,
)
COLLECT(exe, command_exe, analysis.binaries, analysis.datas, command.binaries, command.datas, name="Natterpad", upx=False)
