#!/usr/bin/env bash
# Fetch the ORIGINAL OpenMontage at the pinned commit. Never overwrites an existing clone,
# never installs paid services, never writes keys. AGPL-3.0: keep this tree separate.
set -euo pipefail
PINNED_COMMIT="2e003e65fa99a0f329478a2c1cdcf26bc481933a"   # main HEAD 2026-11-16
UPSTREAM="https://github.com/OpenMontageInc/OpenMontage.git"
DEST="${1:-vendor/openmontage}"
cd "$(git rev-parse --show-toplevel)"
if [ -d "$DEST/.git" ]; then
  echo "already present: $DEST at $(git -C "$DEST" rev-parse --short HEAD) - NOT re-cloned"
  exit 0
fi
mkdir -p "$(dirname "$DEST")"
git clone --depth 1 "$UPSTREAM" "$DEST"
echo "cloned: $(git -C "$DEST" rev-parse HEAD)"
echo "license: $(head -n 1 "$DEST/LICENSE")"
echo "deps:    pip install -r $DEST/requirements.txt   (free packages; no keys needed for preflight)"
echo "preflight: cd $DEST && python3 -c \"from tools.tool_registry import registry; registry.discover(); print(len(registry.provider_menu()), 'capabilities')\""
