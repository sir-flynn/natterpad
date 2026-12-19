"""What System Settings calls the permission to type into other apps."""

OVERRIDE = "System & App Protection Override"


def control_page(version: str) -> str:
    """macOS 27 renamed the Accessibility page, and 27.3 moved apps like this one to a new page."""
    major, minor = (int(part) for part in (version.split(".") + ["0"])[:2])
    if major < 27:
        return "Accessibility"
    return "Device Control and Data Access" if (major, minor) < (27, 3) else OVERRIDE
