#!/usr/bin/env bash
# Installs the udev rule (sudo) and enables the natterpad user service.
# With --no-start, which updates use, the service is left running, stopped or turned off, as it is.
set -euo pipefail
root="$(dirname "$(readlink -f "$0")")"
cd "$root"
# systemd and sed both give special meaning to other characters.
[[ $root =~ ^[A-Za-z0-9/._+-]+$ ]] || { echo "Move this folder to a path without spaces or symbols: $root" >&2; exit 1; }
[[ -x .venv/bin/python ]] || { echo "Run uv sync --locked first." >&2; exit 1; }
sudo install -m 644 deploy/70-natterpad.rules /etc/udev/rules.d/70-natterpad.rules
sudo udevadm control --reload
sudo udevadm trigger --subsystem-match=input --subsystem-match=hidraw --action=change
.venv/bin/python -m natterpad.linux.old_name install  # retires VibeKey, the old name, and keeps its data
mkdir -p "${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
sed "s|@NATTERPAD_ROOT@|$root|g" deploy/natterpad.service \
  > "${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/natterpad.service"
link="$HOME/.local/bin/natterpad"
mkdir -p "$HOME/.local/bin"
if [[ -e $link || -L $link ]] && [[ $(readlink "$link") != */run.sh ]]; then
  echo "Skipped the natterpad command, because $link is something else. Use $root/run.sh stats" >&2
else
  ln -sfn "$root/run.sh" "$link"
fi
systemctl --user daemon-reload
if [[ ${1:-} != --no-start ]]; then
  systemctl --user enable --now natterpad.service
fi
if [[ ${XDG_CURRENT_DESKTOP:-} == *GNOME* ]]; then
  gnome/install.sh
fi
