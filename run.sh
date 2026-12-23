#!/usr/bin/env bash
# Launches the Natterpad daemon with the venv's bundled CUDA libraries.
# install.sh also links it as the `natterpad` command, for settings, names and stats.
set -euo pipefail
command="$(basename "$0")"
cd "$(dirname "$(readlink -f "$0")")"
if [[ ${1:-} == update ]] && git rev-parse --quiet --verify refs/natterpad/previous > /dev/null 2>&1; then
  # An update was cut short, so the files here may be half changed. The version before it puts itself back.
  previous="$(mktemp -d)"
  trap 'rm -rf "$previous"' EXIT
  git archive refs/natterpad/previous natterpad | tar -x -C "$previous"
  python="$PWD/.venv/bin/python"
  "$python" -c "" 2> /dev/null || python=python3
  (folder="$PWD"; cd "$previous"; "$python" -m natterpad.linux.recovery "$folder")
  rm -rf "$previous"
  trap - EXIT
fi
.venv/bin/python -m natterpad.linux.old_name >&2  # moves settings, names and stats from VibeKey, once
if [[ $# -gt 0 || $command != run.sh ]]; then
  exec .venv/bin/python -m natterpad.cli "$@"
fi
NV=.venv/lib/python3.12/site-packages/nvidia
export LD_LIBRARY_PATH="$PWD/$NV/cublas/lib:$PWD/$NV/cudnn/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec .venv/bin/python -m natterpad
