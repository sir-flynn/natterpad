#!/bin/sh
# Puts dist/Natterpad.app on a disk image next to a link to Applications, and in the archive that updates use. Run from the repository root.
set -eu
version=$(uv version --short)
image="dist/Natterpad-$version-Apple-silicon.dmg"
folder=build/dmg
rm -rf "$folder" "$image"
mkdir -p "$folder"
# The hardened runtime makes it harder for other programs to load their code into Natterpad and use its permissions.
# Its libraries have no Apple team, so macOS must be told not to compare them. Only the app needs the microphone.
sign() { codesign --force --options runtime --entitlements "$1" --sign - "$2"; }
sign packaging/command-entitlements.plist dist/Natterpad.app/Contents/MacOS/natterpad-command
sign packaging/entitlements.plist dist/Natterpad.app
ditto dist/Natterpad.app "$folder/Natterpad.app"
ln -s /Applications "$folder/Applications"
attempt=1
until hdiutil create -volname Natterpad -srcfolder "$folder" -fs HFS+ -format ULMO -ov "$image"; do
    [ "$attempt" -lt 5 ]  # macOS sometimes says the new disk is busy
    attempt=$((attempt + 1))
    sleep 5
done
archive="dist/Natterpad-$version-Apple-silicon.tar.xz"
tar --no-xattrs --no-mac-metadata -cJf "$archive" -C dist Natterpad.app
du -h "$image" "$archive"
shasum -a 256 "$image" "$archive"
