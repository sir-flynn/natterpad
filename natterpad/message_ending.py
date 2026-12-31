"""Ends a message the way the user writes to that person, though nobody knows yet if the message is complete.

Many people send it with their ordinary keyboard, which can't be waited for. So every phrase gets the ending,
and the next one takes it back if it certainly carries on the same message. Any doubt means no ending, or no deleting.
"""
import os
import time

from .dictation import Focus, Typer
from .other_input import OtherInput
from .recording import Recording
from .styles import load
from .trail import SOONEST, Ending, Trail
from .writing_style import Style, in_app, may_be_same_chat, pick, styled


def _on_last_word(rec: Recording) -> bool:
    return len(rec.text[len(rec.screen):].split()) == 1


class MessageEnding:
    """Used while the typing lock is held, but for wake()."""

    def __init__(self, typer: Typer, focus: Focus, trail: Trail, other_input: OtherInput) -> None:
        self._typer = typer
        self._focus = focus
        self._trail = trail
        self._other_input = other_input
        self._style: Style | None = None  # the one that the ending in the trail is from

    def wake(self, rec: Recording) -> None:
        """Ask while the user still speaks, as a browser can name its text box only a moment after it is first asked."""
        if self._is_wanted(rec):
            self._look_up()

    def look(self, rec: Recording, again: bool = False) -> bool:
        """Find the style before the first word and again before the last. True if that took a moment.

        The user may go to another chat meanwhile, so the ending is used only if both answers are for the same person,
        and no key or the mouse was used during the last one. A first word can be the last too, so look again if
        anything else was typed before it.
        """
        first = not (rec.screen or again)
        if rec.screen and not _on_last_word(rec):
            return False
        if not self._is_wanted(rec):  # any more, perhaps, as the desktop may not answer this time
            rec.style = rec.style and rec.style._replace(ending="")
            return False
        time.sleep(max(0.0, self._trail.at + SOONEST - time.monotonic()))  # so that our own keys are not in the way
        began = time.monotonic()
        style = self._look_up()
        activity = self._focus.last_activity()
        if activity is None or activity >= began:  # the same if the clock moves in steps, as on Windows
            style = style and style._replace(ending="")  # it may be about the chat that the user just left
        if not first and style != rec.style:
            style = style and rec.style and style._replace(ending="")
        rec.style = style
        return True

    def _is_wanted(self, rec: Recording) -> bool:
        """Not where the desktop doesn't say when a key was last used, or where the talk key would look like the user's
        Enter, as an ending could never be taken back.
        """
        return (bool(load()) and (self._other_input.works or not rec.by_keyboard) and bool(rec.window)
                and self._focus.last_activity() is not None)

    def _look_up(self) -> Style | None:
        """None if this app has no style. The text box is asked for its name only if a person there has one."""
        styles = in_app(load(), *self._focus.place())
        if not styles:
            return None
        box = self._focus.text_box() if any(style.person for style in styles) else ""
        style = pick(styles, box) or Style(styles[0].app)
        return style if box else style._replace(person=None)

    def take_back(self, rec: Recording) -> bool:
        """This phrase carries on the message, so what ended the last one goes. True if any keys were sent."""
        if (ending := self._trail.ending) is None:
            return False
        if not (rec.style and self._style and may_be_same_chat(rec.style, self._style)):
            self._trail.forget()
            return False
        self._typer.backspace(len(ending.typed))
        self._typer.type(ending.plain)
        self._trail.take_back(ending, time.monotonic())
        return True

    def stray(self) -> None:
        """The dial has moved the cursor to where the trail can't follow, so there may be words after it."""
        if load():
            self._trail.stray(self._focus.window(), time.monotonic())

    def add(self, rec: Recording) -> None:
        """Before the last word, which is then typed in one go with the ending, so that no Enter comes in between."""
        in_the_middle = self._trail.in_the_middle or self._trail.astray
        if rec.style and _on_last_word(rec) and not in_the_middle and "\n" not in rec.text:
            text = styled(rec.text, rec.style)
            if text != rec.text:
                rec.plain, rec.text = rec.text, text
                rec.fallback = text

    def note(self, rec: Recording) -> None:
        """Remember how the phrase ends, once that has been typed."""
        if rec.plain:
            shared = len(os.path.commonprefix([rec.text, rec.plain]))
            self._trail.end_with(Ending(rec.text[shared:], rec.plain[shared:]))
            self._style = rec.style
