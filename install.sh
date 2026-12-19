#!/usr/bin/env bash
# Installs the udev rule (sudo) and enables the vibekey user service.
set -euo pipefail
root="$(dirname "$(readlink -f "$0")")"
cd "$root"
# systemd and sed both give special meaning to other characters.
[[ $root =~ ^[A-Za-z0-9/._+-]+$ ]] || { echo "Move this folder to a path without spaces or symbols: $root" >&2; exit 1; }
sudo install -m 644 deploy/70-vibekey.rules /etc/udev/rules.d/70-vibekey.rules
sudo udevadm control --reload
sudo udevadm trigger --subsystem-match=input --action=change
mkdir -p "${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
sed "s|@VIBEKEY_ROOT@|$root|g" deploy/vibekey.service \
  > "${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/vibekey.service"
mkdir -p "$HOME/.local/bin"
ln -sf "$root/run.sh" "$HOME/.local/bin/vibekey"
systemctl --user daemon-reload
systemctl --user enable --now vibekey.service
