"""Whether the window in front is for email. Its title is only looked at here, and never kept or logged."""
from .page_title import is_browser, pages, split

# As Windows names the program's file, Linux the app, and macOS the bundle.
_EMAIL_APPS = {
    "outlook", "olk", "hxoutlook", "thunderbird", "betterbird", "mailspring", "evolution", "geary", "kmail",
    "mozilla thunderbird", "com.microsoft.outlook", "com.apple.mail", "org.mozilla.thunderbird",
}
_WEBMAIL = {"Outlook", "Proton Mail", "Yahoo Mail", "Zoho Mail", "iCloud Mail", "Fastmail"}
_OTHER_PAGES = {"Calendar", "People", "Contacts", "Tasks", "To Do", "Notes", "Files"}


def is_email(app: str, title: str) -> bool:
    parts = split(title)
    if parts[0] in _OTHER_PAGES:
        return False
    if app.casefold() in _EMAIL_APPS:
        return True
    return is_browser(app) and any(map(_is_webmail, pages(parts)))


def _is_webmail(page: list[str]) -> bool:
    """Gmail has the address before its name, or before that of a company, so a page about Gmail doesn't count."""
    *before, site = page
    return bool(before) and (site in _WEBMAIL or ("@" in before[-1] and (site == "Gmail" or site.endswith(" Mail"))))
