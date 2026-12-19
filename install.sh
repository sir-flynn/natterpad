#!/usr/bin/env bash
# Installs the udev rule (sudo) and enables the vibekey user service.
set -euo pipefail
root="$(dirname "$(readlink -f "$0")")"
cd "$root"
# systemd and sed both give special meaning to other characters.
[[ $root =~ ^[A-Za-z0-9/._+-]+$ ]] || { echo "Move this folder to a path without spaces or symbols: $root" >&2; exit 1; }
sudo install -m 644 deploy/70-vibekey.rules /etc/udev/rules.d/70-vibekey.rules
sudo udevadm control --reload
sudo udevadm trigger --subsystem-match=input --subsystem-match=hidraw --action=change
mkdir -p "${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
sed "s|@VIBEKEY_ROOT@|$root|g" deploy/vibekey.service \
  > "${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/vibekey.service"
link="$HOME/.local/bin/vibekey"
mkdir -p "$HOME/.local/bin"
if [[ -e $link || -L $link ]] && [[ $(readlink "$link") != */run.sh ]]; then
  echo "Skipped the vibekey command, because $link is something else. Use $root/run.sh stats" >&2
else
  ln -sfn "$root/run.sh" "$link"
fi
systemctl --user daemon-reload
systemctl --user enable --now vibekey.service
if [[ ${XDG_CURRENT_DESKTOP:-} == *GNOME* ]]; then
  gnome/install.sh
fi
