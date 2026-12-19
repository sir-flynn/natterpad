"""What can go wrong with an update. The text of each is shown to the user."""


class UpdateError(Exception):
    """The update was refused or has failed."""


class Unreachable(UpdateError):
    """No answer from GitHub, which is normal when offline."""


class Missing(Unreachable):
    """GitHub has no such file."""
