#!/usr/bin/env bash
# Launches the VibeKey daemon with the venv's bundled CUDA libraries.
# install.sh also links it as the `vibekey` command, which only shows stats.
set -euo pipefail
command="$(basename "$0")"
cd "$(dirname "$(readlink -f "$0")")"
if [[ ${1:-} == stats ]]; then
  shift
  exec .venv/bin/python -m vibekey.report "$@"
elif [[ $# -gt 0 || $command == vibekey ]]; then
  echo "Usage: vibekey stats [--wpm N] [--json] [--reset]" >&2
  exit 2
fi
NV=.venv/lib/python3.12/site-packages/nvidia
export LD_LIBRARY_PATH="$PWD/$NV/cublas/lib:$PWD/$NV/cudnn/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec .venv/bin/python -m vibekey
