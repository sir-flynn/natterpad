# Releasing

Installed copies accept only releases signed with Natterpad's key. Until the setup below is done, releases fail and the app refuses to update.

## Set up once

**1. Make two keys**, on a Linux computer you trust. The second is a spare that never goes to GitHub. This folder is in memory, not on the disk, but it can outlast signing out, so don't skip step 6.

```bash
mkdir -m 700 "$XDG_RUNTIME_DIR/natterpad-keys"
for name in release spare; do
  uv run --locked --isolated --only-group release python packaging/signing_key.py "$XDG_RUNTIME_DIR/natterpad-keys/$name.key"
done
```

**2. Back them up** before you sign out. Attach `release.key` to your password manager as a file, so that the key never reaches the clipboard. Keep `spare.key` offline, such as on two USB sticks in different places, and **not** in the same password manager, so that one break-in can't take both. Check that you can read them back.

**3. Put both public keys in the app**, in `natterpad/updates/trust.py`, and merge that to `main`:

```python
PUBLIC_KEYS: tuple[str, ...] = ("<release public key>", "<spare public key>")
```

**4. Make a protected place for the release key.** In the repository on GitHub, under **Settings**:

1. **Environments** > **New environment**, called exactly `release`.
2. Tick **Required reviewers** and add yourself. Untick **Allow administrators to bypass configured protection rules**.
3. Under **Deployment branches and tags**, choose **Selected branches and tags**, then add a **tag** rule: `v*`.
4. Give it the key, without copying it by hand. Don't make it a repository secret, because every workflow could read that.

   ```bash
   gh secret set NATTERPAD_SIGNING_KEY --env release < "$XDG_RUNTIME_DIR/natterpad-keys/release.key"
   ```

**5. Protect the tags.** **Rules** > **Rulesets** > **New tag ruleset**: target `v*`, restrict creations, updates and deletions, and let only yourself bypass it. Then turn on **Immutable releases** under **General**, if it is offered.

**6. Delete the key files** once the backups work: `rm -r "$XDG_RUNTIME_DIR/natterpad-keys"`.

## The first release

- It has to be **0.2.0** or higher. Copies from before already call themselves 0.1.0, so they would not see a 0.1.0 as new.
- Everyone who installed before the keys were added has to update by hand once, because their copy has none. Say so in the release's notes, with a link to the README's [Updates](README.md#updates).
- In the README, change step 2 of both installs to link to [the latest release](https://github.com/sir-flynn/natterpad/releases/latest), and remove the note in Updates that there is no release yet.

## Release a version

1. Set the same new version, such as `0.2.0`, in `pyproject.toml` and `natterpad/version.py`. Run `uv lock`, and merge to `main`.
2. Optional: on GitHub, **Actions** > **Release** > **Run workflow** does everything except publishing, with a throwaway key.
3. Tag it:

   ```bash
   git switch main && git pull
   git tag -a v0.2.0 -m "Natterpad 0.2.0" && git push origin v0.2.0
   ```

4. Wait for the tests. Before you approve the `sign` job, check that:
   - the run is for the tag that you pushed
   - its commit is the one you tagged: `git rev-parse v0.2.0^{commit}`
   - you know every change since the last release, whose tag goes first here. The first command lists all of them:

     ```bash
     git diff --stat v0.1.9 v0.2.0
     git diff v0.1.9 v0.2.0 -- .github packaging natterpad/version.py natterpad/updates pyproject.toml uv.lock
     ```

     Read all of the second one, because it runs next to the key or decides what does. Read any new file at the top of the repository as well. For the first release there is nothing to compare with, so read those files whole.

   The release then appears with its notes and installers. A release approved after a higher version was tagged is refused.

If something is wrong with a release, publish a higher version. Copies never go back to a lower one by themselves.

## If a key is lost or leaked

- **Release key lost:** restore it from the backup. Without one, put the spare in `NATTERPAD_SIGNING_KEY`, make a new spare, and replace the lost public key with it in `trust.py`. Installed copies accept the spare, so they update as usual.
- **Release key leaked:** do the same at once, and remove the leaked key from `trust.py`. Check the releases for any that you didn't make. The thief also needs access to this repository's releases to reach anyone, so change your GitHub password and tokens too. Copies trust the leaked key until they are updated. A copy that installed a thief's release, such as a 9999.0.0, never sees yours as newer, so it has to be installed again by hand. Say so in the release's notes and a security advisory.
- **Spare leaked:** replace it in `trust.py` and release, signed as usual.
- **Both lost:** no installed copy can be updated any more. Make new keys, release, and ask people to install it again by hand.

Never remove a key from `trust.py` that installed copies still need for their next update, unless it leaked.
