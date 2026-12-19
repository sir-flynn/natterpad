# Releasing

Installed copies accept only releases signed with Natterpad's key. Until the setup below is done, releases fail and the app refuses to update.

## Set up once

**1. Make two keys**, on a computer you trust. The second is a spare that never goes to GitHub.

```bash
mkdir -m 700 ~/natterpad-keys
uv run --no-project --with pynacl==1.6.2 python packaging/signing_key.py ~/natterpad-keys/release.key
uv run --no-project --with pynacl==1.6.2 python packaging/signing_key.py ~/natterpad-keys/spare.key
```

**2. Back them up.** Put both files in your password manager, and the spare on a USB stick kept somewhere else as well. Check that you can read them back.

**3. Put both public keys in the app**, in `natterpad/updates/trust.py`, and merge that to `main`:

```python
PUBLIC_KEYS: tuple[str, ...] = ("<release public key>", "<spare public key>")
```

**4. Make a protected place for the release key.** In the repository on GitHub, under **Settings**:

1. **Environments** > **New environment**, called exactly `release`.
2. Tick **Required reviewers** and add yourself.
3. Under **Deployment branches and tags**, choose **Selected branches and tags**, then add a **tag** rule: `v*`.
4. Under **Environment secrets**, add `NATTERPAD_SIGNING_KEY` with the contents of `release.key`. Don't make it a repository secret, because every workflow could read that.

**5. Protect the tags.** **Rules** > **Rulesets** > **New tag ruleset**: target `v*`, restrict creations, updates and deletions, and let only yourself bypass it. Then turn on **Immutable releases** under **General**, if it is offered.

**6. Rename the repository** to `natterpad` before the first release. The app looks for updates at `github.com/sir-flynn/natterpad`, and the release stops if that isn't where it runs.

**7. Delete the key files** from the computer once the backups work.

## Release a version

1. Set the same new version, such as `0.2.0`, in `pyproject.toml` and `natterpad/version.py`. Run `uv lock`, and merge to `main`.
2. Optional: on GitHub, **Actions** > **Release** > **Run workflow** does everything except publishing, with a throwaway key.
3. Tag it:

   ```bash
   git switch main && git pull
   git tag -a v0.2.0 -m "Natterpad 0.2.0" && git push origin v0.2.0
   ```

4. Wait for the tests, then approve the `sign` job. The release appears with its notes and installers.

For the first release, also change step 2 of both installs in the README to link to [the latest release](https://github.com/sir-flynn/natterpad/releases/latest).

If something is wrong with a release, publish a higher version. Copies never go back to a lower one by themselves.

## If a key is lost or leaked

- **Release key lost:** restore it from the backup. Without one, put the spare in `NATTERPAD_SIGNING_KEY`, make a new spare, and replace the lost public key with it in `trust.py`. Installed copies accept the spare, so they update as usual.
- **Release key leaked:** do the same at once, and remove the leaked key from `trust.py`. Check the releases for any that you didn't make. The thief also needs access to this repository's releases to reach anyone, so change your GitHub password and tokens too. Copies trust the leaked key until they are updated.
- **Spare leaked:** replace it in `trust.py` and release, signed as usual.
- **Both lost:** no installed copy can be updated any more. Make new keys, release, and ask people to install it again by hand.

Never remove a key from `trust.py` that installed copies still need for their next update, unless it leaked.
