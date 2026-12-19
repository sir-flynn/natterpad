"""Where updates come from, and who may sign them. Nothing can change this in an installed copy."""

REPOSITORY = "https://github.com/sir-flynn/natterpad"
# Downloads start at github.com, which sends them on to one of the others.
HOSTS = frozenset({"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"})

# Ed25519 public keys, in hexadecimal. A release signed by any one of them is accepted, so a spare key
# can take over. With none, this copy can't check for updates or install them. See RELEASING.md.
PUBLIC_KEYS: tuple[str, ...] = (
    "ae7212115c8424c3ec6a6d41313966c2779c57b5b02a44c1e0864ab68fb45f9f",  # release
    "c209aa3f18639b40a55c7a5efe0b4c00410f250bb83915840ab3f6057ec57f4e",  # spare
)
