#!/bin/sh
# Puts dist/VibeKey.app on a disk image next to a link to Applications. Run from the repository root.
set -eu
version=$(uv version --short)
image="dist/VibeKey-$version-Apple-silicon.dmg"
folder=build/dmg
rm -rf "$folder" "$image"
mkdir -p "$folder"
# The hardened runtime makes it harder for other programs to load their code into VibeKey and use its permissions.
# Its libraries have no Apple team, so macOS must be told not to compare them. Only the app needs the microphone.
sign() { codesign --force --options runtime --entitlements "$1" --sign - "$2"; }
sign packaging/command-entitlements.plist dist/VibeKey.app/Contents/MacOS/vibekey-command
sign packaging/entitlements.plist dist/VibeKey.app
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
