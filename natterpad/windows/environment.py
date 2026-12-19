"""The user's current NATTERPAD_ settings, which a running process does not see change."""
import os
import winreg

_SOURCES = (  # later ones win, as in Windows itself
    (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
    (winreg.HKEY_CURRENT_USER, "Environment"),
)


def _is_setting(name: str) -> bool:
    return name.upper().startswith("NATTERPAD_") or name.upper() == "CUDA_VISIBLE_DEVICES"


def fresh_environment() -> dict[str, str]:
    environment = {name: value for name, value in os.environ.items() if not _is_setting(name)}
    for root, path in _SOURCES:
        with winreg.OpenKey(root, path) as key:
            for index in range(winreg.QueryInfoKey(key)[1]):
                name, value, _kind = winreg.EnumValue(key, index)
                if _is_setting(name):
                    environment[name.upper()] = str(value)
    return environment
