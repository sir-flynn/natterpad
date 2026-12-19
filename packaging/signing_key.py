"""Makes a key that signs releases. RELEASING.md says where each part goes.

Run from the repository root: uv run --locked --isolated --only-group release python packaging/signing_key.py FILE
"""
import os
import sys
from pathlib import Path

from nacl.signing import SigningKey

if len(sys.argv) != 2:
    sys.exit(__doc__)
key = SigningKey.generate()
path = Path(sys.argv[1]).expanduser()
with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:  # never over an old key
    file.write(key.encode().hex() + "\n")
print(f"The private key is in {path}. Never share or commit it.\n"
      f"The public key, for PUBLIC_KEYS in natterpad/updates/trust.py:\n{key.verify_key.encode().hex()}")
