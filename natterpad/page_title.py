"""The name of the website in a browser's window title. Titles are only looked at, and never kept or logged."""
import re

_BROWSER = re.compile(r"chrom|msedge|microsoft.? ?edge|edgemac|firefox|brave|opera|vivaldi|safari", re.IGNORECASE)
_MORE_PAGES = re.compile(r" and \d+ more pages?$")
_PROFILE = re.compile(r"Personal|Work|Profile \d+")
_UNREAD = re.compile(r"\(\d+\+?\) ")
_LONGEST = 300  # characters; the site is named at the end


def is_browser(app: str) -> bool:
    return bool(_BROWSER.search(app))


def split(title: str) -> list[str]:
    return re.split(r" [-–—|] ", title[-_LONGEST:])


def pages(parts: list[str]) -> list[list[str]]:
    """The title up to the name of the website, without what the browser adds.

    Edge can put a profile before its name. It may look like a website, so only the usual ones are left out.
    """
    named = [index for index, part in enumerate(parts) if index and _BROWSER.search(part)]
    page = parts[:named[-1]] if named else parts
    edge = named and "edge" in parts[named[-1]].casefold() and _PROFILE.fullmatch(page[-1])
    return [[*site[:-1], _MORE_PAGES.sub("", site[-1])] for site in ([page, page[:-1]] if edge else [page]) if site]


def site(app: str, title: str) -> str:
    """Such as WhatsApp for "(3) WhatsApp - Google Chrome". Empty if it isn't a browser."""
    return _UNREAD.sub("", pages(split(title))[-1][-1], count=1) if is_browser(app) else ""
