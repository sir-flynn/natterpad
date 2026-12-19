#!/usr/bin/env bash
# Launches the Natterpad daemon with the venv's bundled CUDA libraries.
# install.sh also links it as the `natterpad` command, for settings, names and stats.
set -euo pipefail
command="$(basename "$0")"
cd "$(dirname "$(readlink -f "$0")")"
.venv/bin/python -m natterpad.linux.old_name  # moves settings, names and stats from VibeKey, once
if [[ $# -gt 0 || $command != run.sh ]]; then
  exec .venv/bin/python -m natterpad.cli "$@"
fi
NV=.venv/lib/python3.12/site-packages/nvidia
export LD_LIBRARY_PATH="$PWD/$NV/cublas/lib:$PWD/$NV/cudnn/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec .venv/bin/python -m natterpad
