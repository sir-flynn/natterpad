# Security

Please report security problems through [GitHub's private form](https://github.com/sir-flynn/natterpad/security/advisories/new), not a public issue. Fixes go into the next release.

## How updates are protected

Each release has a small description of it, signed with an Ed25519 key. It holds the version, the git commit, and the size and SHA-256 of each installer. The public keys are part of the app (`natterpad/updates/trust.py`). GitHub never holds the private key outside the release workflow's protected environment.

| Threat | What stops it |
| --- | --- |
| Someone on the network, or a redirect to another site | HTTPS only, to `github.com` and the two hosts it keeps release files on. Anything else is refused. |
| Someone who can change the files of a release, such as with a stolen GitHub token | They can't sign. The signature is checked before anything else in the description is read, and the download before it is run. |
| A moved or replaced git tag (Linux) | The tag must be the signed commit. |
| An old, vulnerable version offered as new | Only a higher version is accepted, and the version is part of what is signed. |
| Huge, endless or stalled downloads | Limits on size and time. |
| Another program swapping the file after the check | On Windows the installer is locked from before the check until it has started. On a Mac the download has no name on the disk, and is unpacked straight from the file that was checked. |
| Text from the network reaching a shell or a path | Versions are three plain numbers, names and addresses are built by the app, and no shell is used. |
| A pull request or branch that tries to sign | The key is given only to version tags, once the owner approves. |

**Not covered:**

- Someone who can change the code on `main`, approve a release or steal the signing key together with access to the releases. They could publish a bad version.
- A program that already runs as you. It could change the installed app itself, without needing an update.
- Someone who blocks GitHub, or keeps showing you the current release. You would not hear about a new one.
- The first install. Windows and macOS don't know who made the installer, so download it only from this repository. With the [GitHub CLI](https://cli.github.com), `gh attestation verify FILE --repo sir-flynn/natterpad` shows that this repository's release workflow built it.
- The Python packages themselves. They are pinned by checksum in `uv.lock`.
