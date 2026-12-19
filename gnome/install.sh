#!/usr/bin/env bash
# Adds the GNOME extension that says which screen is in use. GNOME loads it at the next login.
set -euo pipefail
uuid="natterpad@sir-flynn.github.io"
source="$(dirname "$(readlink -f "$0")")/$uuid"
target="${XDG_DATA_HOME:-$HOME/.local/share}/gnome-shell/extensions/$uuid"
mkdir -p "$target"
install -m 644 "$source/metadata.json" "$source/extension.js" "$target/"
enabled="$(gsettings get org.gnome.shell enabled-extensions)"
if [[ $enabled != *"'$uuid'"* ]]; then
  [[ $enabled == *"[]" ]] && enabled="['$uuid']" || enabled="${enabled%]}, '$uuid']"
  gsettings set org.gnome.shell enabled-extensions "$enabled"
fi
echo "Log out and back in, so that the pop-up appears only on the screen you are using."
