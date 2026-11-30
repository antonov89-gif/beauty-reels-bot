#!/usr/bin/env bash
# Regenerate transfer/MANIFEST.sha256 so the package can be verified after any copy/transfer.
set -euo pipefail
cd "$(dirname "$0")"
: > MANIFEST.sha256
find . -type f ! -name MANIFEST.sha256 ! -name '*.tar.gz' -print0 | sort -z \
  | xargs -0 sha256sum >> MANIFEST.sha256
echo "MANIFEST.sha256: $(wc -l < MANIFEST.sha256) entries"
