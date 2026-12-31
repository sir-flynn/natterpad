"""Whether the user has used anything but the talk key on their keyboard."""
from typing import Protocol


class OtherInput(Protocol):
    """The desktop counts that key as activity too, though it is never the Enter or the click that sends a message."""

    @property
    def works(self) -> bool:
        """False if that key can't be told from the others here."""

    def watch(self, seconds: float) -> None:
        """Begin now, after a key that Natterpad has sent itself."""

    def last_used(self) -> float | None:
        """When anything else was last used, on the time.monotonic() clock. None if that isn't certain.

        Any other key or the mouse, used after watch(), makes it uncertain until the next watch().
        """


class Untold:
    """For systems where nothing can tell them apart yet."""
    works = False

    def watch(self, seconds: float) -> None: ...

    def last_used(self) -> None: ...
