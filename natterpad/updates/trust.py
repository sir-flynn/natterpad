"""Where updates come from, and who may sign them. Nothing can change this in an installed copy."""

REPOSITORY = "https://github.com/sir-flynn/natterpad"
# Downloads start at github.com, which sends them on to one of the others.
HOSTS = frozenset({"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"})

# Ed25519 public keys, in hexadecimal. A release signed by any one of them is accepted, so a spare key
# can take over. With none, this copy can't check for updates or install them. See RELEASING.md.
PUBLIC_KEYS: tuple[str, ...] = ()
