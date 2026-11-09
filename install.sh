#!/usr/bin/env bash
# Installs the udev rule (sudo) and enables the vibekey user service.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
sudo install -m 644 deploy/70-vibekey.rules /etc/udev/rules.d/70-vibekey.rules
sudo udevadm control --reload
sudo udevadm trigger --subsystem-match=input --action=change
mkdir -p ~/.config/systemd/user
install -m 644 deploy/vibekey.service ~/.config/systemd/user/vibekey.service
systemctl --user daemon-reload
systemctl --user disable vibekey.service 2>/dev/null || true
systemctl --user enable --now vibekey.service
