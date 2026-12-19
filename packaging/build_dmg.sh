#!/bin/sh
# Puts dist/VibeKey.app on a disk image next to a link to Applications. Run from the repository root.
set -eu
version=$(uv version --short)
image="dist/VibeKey-$version-Apple-silicon.dmg"
folder=build/dmg
rm -rf "$folder" "$image"
mkdir -p "$folder"
ditto dist/VibeKey.app "$folder/VibeKey.app"
ln -s /Applications "$folder/Applications"
hdiutil create -quiet -volname VibeKey -srcfolder "$folder" -fs HFS+ -format ULMO "$image"
du -h "$image"
shasum -a 256 "$image"
