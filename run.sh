#!/usr/bin/env bash
# Launches the VibeKey daemon with the venv's bundled CUDA libraries.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
NV=.venv/lib/python3.12/site-packages/nvidia
export LD_LIBRARY_PATH="$PWD/$NV/cublas/lib:$PWD/$NV/cudnn/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec .venv/bin/python -m vibekey
