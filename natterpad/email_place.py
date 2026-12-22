"""Whether the window in front is for email. Its title is only looked at here, and never kept or logged."""
import re

# As Windows names the program's file, Linux the app, and macOS the bundle.
_EMAIL_APPS = {
    "outlook", "olk", "hxoutlook", "thunderbird", "betterbird", "mailspring", "evolution", "geary", "kmail",
    "mozilla thunderbird", "com.microsoft.outlook", "com.apple.mail", "org.mozilla.thunderbird",
}
_BROWSER = re.compile(r"chrom|msedge|microsoft.? ?edge|edgemac|firefox|brave|opera|vivaldi|safari", re.IGNORECASE)
_WEBMAIL = {"Outlook", "Proton Mail", "Yahoo Mail", "Zoho Mail", "iCloud Mail", "Fastmail"}
_OTHER_PAGES = {"Calendar", "People", "Contacts", "Tasks", "To Do", "Notes", "Files"}
_MORE_PAGES = re.compile(r" and \d+ more pages?$")
_PROFILE = re.compile(r"Personal|Work|Profile \d+")
_LONGEST = 300  # characters; the site is named at the end


def is_email(app: str, title: str) -> bool:
    parts = re.split(r" [-–—|] ", title[-_LONGEST:])
    if parts[0] in _OTHER_PAGES:
        return False
    if app.casefold() in _EMAIL_APPS:
        return True
    return bool(_BROWSER.search(app)) and any(map(_is_webmail, _sites(parts)))


def _sites(parts: list[str]) -> list[list[str]]:
    """The title up to the name of the website, without what the browser adds.

    Edge can put a profile before its name. It may look like a website, so only the usual ones are left out.
    """
    named = [index for index, part in enumerate(parts) if index and _BROWSER.search(part)]
    page = parts[:named[-1]] if named else parts
    edge = named and "edge" in parts[named[-1]].casefold() and _PROFILE.fullmatch(page[-1])
    return [[*site[:-1], _MORE_PAGES.sub("", site[-1])] for site in ([page, page[:-1]] if edge else [page]) if site]


def _is_webmail(page: list[str]) -> bool:
    """Gmail has the address before its name, or before that of a company, so a page about Gmail doesn't count."""
    *before, site = page
    return bool(before) and (site in _WEBMAIL or ("@" in before[-1] and (site == "Gmail" or site.endswith(" Mail"))))
