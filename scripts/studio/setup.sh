#!/bin/sh
# Idempotent studio setup (stdlib only, no heavy installs, no secrets).
set -e
cd "$(dirname "$0")/../.."
echo "MASTER STUDIO V6.0 setup check"
python3 scripts/studio/bootstrap.py
python3 scripts/studio/graph.py build
python3 scripts/studio/discover.py
python3 -m unittest discover -s tests -v
echo "setup OK (ffmpeg/pytest/PIL/GPU remain NOT VERIFIED in Arena — see docs/CAPABILITY_LIMITS.md)"
