"""The `natterpad stats` command."""
import argparse
import json
from datetime import date

from . import stats
from .config import STATS_FILE
from .dashboard import render
from .terminal import fit, use_colour


def _positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return number


def _confirmed() -> bool:
    try:
        return input("Delete all your stats? This can't be undone. [y/N] ").strip().lower() == "y"
    except EOFError:
        print()
        return False


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--wpm", type=_positive, help="set your typing speed, which is then remembered")
    parser.add_argument("--json", action="store_true", help="print the saved counts")
    parser.add_argument("--reset", action="store_true", help="delete every saved count")


def run(options: argparse.Namespace) -> None:
    if options.reset:
        if _confirmed():
            stats.reset()
            print("Stats deleted.")
        return
    try:
        if options.wpm:
            stats.remember_wpm(options.wpm)
        data = stats.load()
    except ValueError:
        raise ValueError(f"the stats file is damaged: {STATS_FILE}") from None
    if options.json:
        print(json.dumps(data, indent=2))
    else:
        print(fit(render(data, date.today(), colour=use_colour())))
