#!/bin/sh
# Puts dist/VibeKey.app on a disk image next to a link to Applications. Run from the repository root.
set -eu
version=$(uv version --short)
image="dist/VibeKey-$version-Apple-silicon.dmg"
folder=build/dmg
rm -rf "$folder" "$image"
mkdir -p "$folder"
# The hardened runtime stops other programs from loading their code into VibeKey to use its permissions.
# Its libraries have no Apple team, so macOS must be told not to compare them.
for program in dist/VibeKey.app/Contents/MacOS/vibekey-command dist/VibeKey.app; do
    codesign --force --options runtime --entitlements packaging/entitlements.plist --sign - "$program"
done
ditto dist/VibeKey.app "$folder/VibeKey.app"
ln -s /Applications "$folder/Applications"
attempt=1
until hdiutil create -volname VibeKey -srcfolder "$folder" -fs HFS+ -format ULMO -ov "$image"; do
    [ "$attempt" -lt 5 ]  # macOS sometimes says the new disk is busy
    attempt=$((attempt + 1))
    sleep 5
done
du -h "$image"
shasum -a 256 "$image"
