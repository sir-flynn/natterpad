"""The `natterpad` command: settings, names, styles, stats, battery, updates and restart."""
import argparse
import logging
import sys

from . import names, report, settings, suggestions
from .battery import ask
from .connected import is_connected
from .mcp_server import serve
from .settings_watch import MODEL_SETTINGS
from .terminal import Pen, use_colour
from .updates.errors import UpdateError
from .version import VERSION

if sys.platform == "win32":
    from .windows.keypad_link import exchange
    from .updates.report import update
    from .windows.control import restart
elif sys.platform == "darwin":
    from .macos.keypad_link import exchange
    from .macos.control import restart
    from .updates.report import update
else:
    from .linux.keypad_link import exchange
    from .linux.control import restart
    from .linux.styles_command import add_command as add_styles
    from .linux.update import update

# Without the keypad these do nothing. Elsewhere than on Linux, any keyboard can send its keys.
_KEYPAD_ONLY = ("talk-key", "lights", "light-level", "talk-light", "dial",
                *(("cancel-key",) if sys.platform == "linux" else ()))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="natterpad", description="Control Natterpad.")
    parser.add_argument("--version", action="version", version=VERSION)
    commands = parser.add_subparsers(required=True, metavar="COMMAND")

    options = commands.add_parser("settings", help="show or change settings, including the keys")
    options.set_defaults(run=lambda _options: _show_settings())
    actions = options.add_subparsers(metavar="ACTION")
    setter = actions.add_parser("set", help="change a setting", epilog=_settings_help(),
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    setter.add_argument("name", choices=settings.SETTINGS, metavar="NAME")
    setter.add_argument("value", metavar="VALUE")
    setter.set_defaults(run=_set)
    resetter = actions.add_parser("reset", help="put one setting, or all of them, back to the default")
    resetter.add_argument("name", choices=settings.SETTINGS, metavar="NAME", nargs="?")
    resetter.set_defaults(run=_reset)

    options = commands.add_parser("names", help="show or change the names with a fixed spelling")
    options.set_defaults(run=lambda _options: _show_names())
    actions = options.add_subparsers(metavar="ACTION")
    for action, change, text in (("add", _add_name, "always spell a name this way"),
                                 ("remove", _remove_name, "stop correcting a name")):
        command = actions.add_parser(action, help=text)
        command.add_argument("name", nargs="+")
        command.add_argument("--heard", metavar="WORDS", action="append", default=[],
                             help="what is written instead when the name is misheard. Can be repeated")
        command.set_defaults(run=change)

    if sys.platform == "linux":
        add_styles(commands)

    options = commands.add_parser("stats", help="show your dictation stats")
    report.add_arguments(options)
    options.set_defaults(run=report.run)

    commands.add_parser("battery", help="show the keypad's battery level").set_defaults(
        run=lambda _options: _show_battery())
    commands.add_parser("update", help="install the newest version" if sys.platform == "linux"
                        else "see if there is a newer version").set_defaults(run=lambda _options: update())
    commands.add_parser("mcp", help="let an AI agent suggest names and styles. Started by its app"
                        if sys.platform == "linux" else "let an AI agent teach Natterpad names. Started by the agent's "
                        "app").set_defaults(run=lambda _options: serve())
    commands.add_parser("restart", help="restart Natterpad").set_defaults(
        run=lambda _options: restart())
    return parser


def _settings_help() -> str:
    return "settings:\n" + "\n".join(f"  {name:<14}{item.help}" for name, item in settings.SETTINGS.items())


def _show_settings() -> None:
    """Every setting, with the changed ones standing out."""
    pen = Pen(use_colour())
    keypad = is_connected()
    print()
    for name, item in settings.SETTINGS.items():
        value = settings.get(name)
        shown = value if value == item.default else pen.mark(value)
        gap = " " * (12 - len(value))
        source = f"  (from {item.variable(name)})" if settings.overridden(name) else ""
        missing = "  (no keypad connected)" if name in _KEYPAD_ONLY and not keypad else ""
        print(f"  {pen.strong(f'{name:<14}')}{shown}{gap}{pen.quiet(item.help + source + missing)}")
    print("\n  Change one with: natterpad settings set talk-key F15\n")


def _show_battery() -> None:
    try:
        battery = ask(exchange)
    except PermissionError:
        raise OSError("not allowed to ask the keypad. Run ./install.sh again to allow it") from None
    if battery is None:
        raise OSError("the keypad did not answer. Press one of its keys to wake it, then try again")
    print(f"Keypad battery: {battery}")


def _set(options: argparse.Namespace) -> None:
    value = settings.change(options.name, options.value)
    print(f"{options.name} is now {value}.{_loading(options.name)}")
    if settings.overridden(options.name):
        variable = settings.Setting.variable(options.name)
        print(f"It has no effect while the environment variable {variable} is set.")
    elif options.name == "keyboard-key" and value != settings.NO_KEY and sys.platform == "linux":
        print("Your desktop now asks whether Natterpad may use this key.")


def _reset(options: argparse.Namespace) -> None:
    settings.reset(options.name)
    print(f"{options.name or 'Every setting'} is back to the default.{_loading(options.name)}")


def _loading(name: str | None) -> str:
    """Everything else is in use within a second."""
    return " Natterpad is loading it, and uses the old one until then." if name in MODEL_SETTINGS else ""


def _show_names() -> None:
    print(*names.load(), sep="\n")
    if count := len(suggestions.waiting()):
        print(f"\nNot in use: {count} waiting for your answer. For that, choose Answer a question in Natterpad's "
              "menu or settings.")
        if sys.platform == "linux":
            print("If that opens a terminal, install gir1.2-gtk-4.0 first, as the question is asked in a window.")


def _add_name(options: argparse.Namespace) -> None:
    print(f"Added {names.add(" ".join(options.name), options.heard).after}.")


def _remove_name(options: argparse.Namespace) -> None:
    before = names.remove(" ".join(options.name), options.heard)
    print(f"Removed {f'{', '.join(options.heard)} from {before.name}' if options.heard else before}.")


def main() -> None:
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    options = _parser().parse_args()
    try:
        options.run(options)
    except (OSError, ValueError, UpdateError) as err:
        sys.exit(f"natterpad: {err}")


if __name__ == "__main__":
    main()
