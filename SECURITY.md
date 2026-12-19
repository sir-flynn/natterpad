# Security

Please report security problems through [GitHub's private form](https://github.com/sir-flynn/natterpad/security/advisories/new), not a public issue. Fixes go into the next release.

## How updates are protected

Each release has a small description of it, signed with an Ed25519 key. It holds the version, the git commit, and the size and SHA-256 of each installer, including the Mac disk image. The app checks what it downloads itself. To check the disk image by hand, use `gh attestation verify` as below. The public keys are part of the app (`natterpad/updates/trust.py`). GitHub never holds the private key outside the release workflow's protected environment.

| Threat | What stops it |
| --- | --- |
| Someone on the network, or a redirect to another site | HTTPS only, to `github.com` and the two hosts it keeps release files on. Anything else is refused. |
| Someone who can change the files of a release, such as with a stolen GitHub token | They can't sign. The signature is checked before anything else in the description is read, and the download before it is run. |
| A moved or replaced git tag (Linux) | Tags are ignored. Exactly the signed commit is fetched. |
| An old, vulnerable version offered as new | Only a higher version is accepted, and the version is part of what is signed. |
| Huge, endless or stalled downloads | Limits on size and time. On Linux git itself has no size limit, so the system stops it at 200 MB for one file and Natterpad stops it after 10 minutes. |
| Another program swapping the file after the check | On Windows the installer is locked from before the check until it has started. On a Mac the download has no name on the disk, and is unpacked straight from the file that was checked. |
| Text from the network reaching a shell or a path | Versions are three plain numbers, names and addresses are built by the app, and no shell is used. |
| A pull request or branch that tries to sign | The key is given only to version tags, once the owner approves. |
| A build job that swaps another job's installer | The signing job compares each file with the SHA-256 that its own build job reported. The job that installs an unchecked sound driver is left out of releases. |
| An old release that is approved late | The signing job checks again that no higher version is tagged. |

**Not covered:**

- Someone with the owner's GitHub account, or a token with administrator rights. They can change the workflow, the `release` environment and who approves, and so reach the signing key.
- Someone who can change the code on `main`, approve a release or steal the signing key together with access to the releases. They could publish a bad version.
- Anything a signed release does. On Linux it can run `install.sh` again, which uses `sudo`. `natterpad update` takes back the `sudo` approval that it asked for once that is done, but leaves one that you had already given. On Windows and Mac an update may not show the SmartScreen or Gatekeeper warnings of a first install. Natterpad's signature is then the only check.
- A program that already runs as you. It could change the installed app itself, without needing an update.
- Someone who blocks GitHub, or keeps showing you the current release. You would not hear about a new one.
- The first install. Windows and macOS don't know who made the installer, so download it only from this repository. With the [GitHub CLI](https://cli.github.com), `gh attestation verify FILE --repo sir-flynn/natterpad` shows that this repository's release workflow built it.
- The Python packages themselves. They are pinned by checksum in `uv.lock`.
