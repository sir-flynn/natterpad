# Builds dist/VibeKey, the folder that the installer ships.
# Run from the repository root: uv run pyinstaller packaging/vibekey.spec
import sys
from importlib.metadata import distributions
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, copy_metadata

ROOT = Path(SPECPATH).parent
sys.path.insert(0, str(ROOT))  # PyInstaller does not look for the app here by itself

from vibekey.windows.icon import draw_app_icon  # noqa: E402

ICON = ROOT / "build" / "vibekey.ico"
ICON.parent.mkdir(exist_ok=True)
draw_app_icon().save(ICON, sizes=[(size, size) for size in (16, 24, 32, 48, 64, 256)])

BUILD_ONLY = {"altgraph", "pefile", "pip", "pyinstaller", "pyinstaller-hooks-contrib", "pywin32-ctypes", "setuptools"}
licences = [entry for package in distributions() if package.name.lower() not in BUILD_ONLY
            for entry in copy_metadata(package.name)]

analysis = Analysis(
    [str(ROOT / "vibekey" / "__main__.py")],
    pathex=[str(ROOT)],
    datas=[(str(ROOT / "LICENSE"), "."), *collect_data_files("faster_whisper"), *licences],
    binaries=collect_dynamic_libs("ctranslate2"),
    excludes=["tkinter", "vibekey.linux"],
)
command = Analysis([str(ROOT / "packaging" / "command.py")], pathex=[str(ROOT)],
                   excludes=["tkinter", "vibekey.linux"])
command_exe = EXE(
    PYZ(command.pure), command.scripts, exclude_binaries=True, name="VibeKeyCommand",
    icon=str(ICON), console=True, upx=False,
)
exe = EXE(
    PYZ(analysis.pure), analysis.scripts, exclude_binaries=True, name="VibeKey",
    icon=str(ICON), console=False, upx=False,
)
COLLECT(exe, command_exe, analysis.binaries, analysis.datas, command.binaries, command.datas, name="VibeKey", upx=False)
