"""`natterpad styles`: the user's writing styles, and what Natterpad can tell about the chat in front.

Names of apps and people are printed for the user, and never logged.
"""
import argparse
import time

from .. import consent, settings
from ..page_title import is_browser, site
from ..styles import load, parse, styles_file
from ..writing_style import Style, in_app, person_in, pick
from .accessibility import TURN_ON, switched_off
from .focus import DesktopFocus
from .other_input import is_combination

_SECONDS = 5  # to click into a chat
_PATIENCE, _GAP = 2.0, 0.2  # a browser may name its text box only a moment after it is first asked
_LONGEST = 200  # characters of a name, which can come from a website
_HOW_TO_TURN_ON = f"""\
The desktop's accessibility switch is off, so browsers don't tell Natterpad which chat is open. To turn it on, run:
  {TURN_ON}
Then close your browser and open it again. With the switch on, your other programs can also read what is in your apps.
To turn it off again, run the same with false at the end."""


def add_command(commands: argparse._SubParsersAction) -> None:
    options = commands.add_parser("styles", help="show how you write in each app, and to whom")
    options.set_defaults(run=lambda _options: _show())
    actions = options.add_subparsers(metavar="ACTION")
    actions.add_parser("look", help="see which app and person Natterpad can tell, and the line to copy").set_defaults(
        run=lambda _options: _look())


def _show() -> None:
    """load() itself tells which lines are not understood."""
    styles = load()
    print(*(styles or ["No styles are in use."]), sep="\n")
    print(f"\nTo change them, choose My styles in Natterpad's settings, or edit {styles_file()}\n"
          "They are used in the pop-up on GNOME, with the Vibe Key or a key on your keyboard.")
    if settings.get("display") != "popup":
        print("\nThey have no effect now, as the display setting isn't popup.")
    _warn_of_combination()
    if switched_off():
        print(f"\n{_HOW_TO_TURN_ON}")


def _warn_of_combination() -> None:
    if (known := consent.shortcut()) and is_combination(known[1]):
        print(f"\nStyles have no effect for what you say with {known[1]}, as only a single key can be told from the "
              "others that you press.")


def _look() -> None:
    print(f"Click into the box where you write the message. Natterpad looks in {_SECONDS} seconds.", flush=True)
    time.sleep(_SECONDS)
    focus = DesktopFocus()
    app, title, box = _ask(focus)
    print(f"\n{_describe(app, title, box)}")
    if focus.last_activity() is None:
        print("\nStyles have no effect here, as this desktop doesn't tell when a key was last used. GNOME does.")
    _warn_of_combination()


def _ask(focus: DesktopFocus) -> tuple[str, str, str]:
    until = time.monotonic() + _PATIENCE
    while True:
        app, title = focus.place()
        box = focus.text_box()
        if box or time.monotonic() >= until:
            return app, title, box
        time.sleep(_GAP)


def _describe(app: str, title: str, box: str) -> str:
    name = _printable(site(app, title) if is_browser(app) else app)
    if not name:
        return _HOW_TO_TURN_ON if switched_off() else (
            "Natterpad can't tell which app or website this is. If you have just turned the accessibility switch on, "
            "close the app and open it again.")
    person = _printable(person_in(box))
    if person:
        found = f"Person: {person}"
    elif box:
        found = f"Person: not known, as the text box is only called: {_printable(box)}"
    else:
        found = "Person: not known, as no text box in use was found, or it has no name"
    lines = [line for line in (Style(name, person, "xx", full_stop=False) if person else None,
                               Style(name, full_stop=False)) if line and _works(line, app, title, box)]
    used = pick(in_app(load(), app, title), box)
    return "\n".join([
        f"App: {name}", found,
        *(["", "Lines that you can copy into My styles, and change:", *(f"  {line}" for line in lines)] if lines else
          ["", "A name like this can't be used in a style."]),
        "", f"Your style here: {used or 'none'}"])


def _works(style: Style, app: str, title: str, box: str) -> bool:
    """Whether its line would really be used here, as a name can hold a comma or characters that can't be shown."""
    line = str(style)
    try:
        return not line.startswith("#") and pick(in_app((parse(line),), app, title), box) == style
    except ValueError:
        return False


def _printable(name: str) -> str:
    """A website chooses its names itself, so nothing in them may control the terminal or change how a line looks."""
    return "".join(sign for sign in " ".join(name.split()) if sign.isprintable())[:_LONGEST]
