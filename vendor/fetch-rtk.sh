#!/usr/bin/env bash
# Fetch the ORIGINAL RTK source (Apache-2.0, rtk-ai/rtk) — NOT the same-named PyPI/npm packages.
# RTK's own INSTALL.md: "AI assistants should ALWAYS verify if RTK is already installed before
# attempting installation" and "DO NOT reinstall". This script honours that: it never reinstalls.
set -euo pipefail
UPSTREAM="https://github.com/rtk-ai/rtk.git"
DEST="${1:-vendor/rtk}"
cd "$(git rev-parse --show-toplevel)"

# 1) Already installed and CORRECT? (rtk gain is the identity check; 'rtk --version' can be the
#    wrong tool - Rust Type Kit. PyPI 'rtk' is a different project by Ryanteck LTD: never install it.)
if command -v rtk >/dev/null 2>&1 && rtk gain >/dev/null 2>&1; then
  echo "RTK already installed and correct (rtk gain works) - NOT re-installed"
  rtk --version 2>/dev/null || true
  exit 0
fi
if command -v rtk >/dev/null 2>&1; then
  echo "WARNING: 'rtk' is on PATH but 'rtk gain' fails -> this is the WRONG rtk (Rust Type Kit)."
  echo "         Upstream fix: cargo uninstall rtk, then install from rtk-ai/rtk."
fi

# 2) Source (git clone works even where release-asset downloads are blocked)
if [ -d "$DEST/.git" ]; then
  echo "source already present: $DEST at $(git -C "$DEST" rev-parse --short HEAD)"
else
  mkdir -p "$(dirname "$DEST")"
  git clone --depth 1 "$UPSTREAM" "$DEST"
fi
cd "$DEST"
echo "license: $(head -n 1 LICENSE)"
python3 - <<'PY'
import re
t = open('Cargo.toml').read()
g = lambda k: (re.search(rf'^{k}\s*=\s*"?([^"\n]+)"?', t, re.M) or [None, '?'])[1]
print(f"crate: {g('name')} {g('version')} | license {g('license')} | edition {g('edition')} | rust-version {g('rust-version')}")
PY

echo
echo "binary routes (need a host with normal network or a Rust toolchain):"
echo "  curl -fsSL https://raw.githubusercontent.com/rtk-ai/rtk/master/install.sh | sh   # release asset"
echo "  cargo install --git https://github.com/rtk-ai/rtk rtk                              # from source"
echo "  winget install rtk-ai.rtk                                                          # Windows"
echo "ALWAYS verify afterwards:  rtk gain   (must print the savings dashboard)"
