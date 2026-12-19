"""Collects the licence files of every package that the installed app contains."""
from importlib.metadata import distributions

from PyInstaller.utils.hooks import copy_metadata

_BUILD_ONLY = {"altgraph", "macholib", "pefile", "pip", "pyinstaller", "pyinstaller-hooks-contrib", "pywin32-ctypes",
               "setuptools"}


def licences() -> list[tuple[str, str]]:
    return [entry for package in distributions() if package.name.lower() not in _BUILD_ONLY
            for entry in copy_metadata(package.name)]
