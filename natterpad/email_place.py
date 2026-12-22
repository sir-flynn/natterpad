"""Whether the window in front is for email. Its title is only looked at here, and never kept or logged."""
import re

# As Windows names the program's file, Linux the app, and macOS the bundle.
_EMAIL_APPS = {
    "outlook", "olk", "hxoutlook", "thunderbird", "betterbird", "mailspring", "evolution", "geary", "kmail",
    "mozilla thunderbird", "com.microsoft.outlook", "com.apple.mail", "org.mozilla.thunderbird",
}
_BROWSER = re.compile(r"chrom|msedge|microsoft edge|edgemac|firefox|brave|opera|vivaldi|safari|browser", re.IGNORECASE)
_SEPARATOR = r"[-–—|]"
_WEBMAIL = re.compile(
    rf"(?:^|{_SEPARATOR} ?)(?:Gmail|Outlook|Proton Mail|Yahoo Mail|Zoho Mail|iCloud Mail|Fastmail)"
    rf"(?= ?{_SEPARATOR}| and \d+ more |$)"
    rf"|\S+@\S+\.\w+ {_SEPARATOR} [^-–—|]*\bMail\b")  # the Gmail of a company, under the company's name


def is_email(app: str, title: str) -> bool:
    return app.casefold() in _EMAIL_APPS or bool(_BROWSER.search(app) and _WEBMAIL.search(title))
