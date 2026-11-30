#!/usr/bin/env bash
# Run INSIDE youtube-content-factory (Kimi base). Pulls the Arena transfer package from the public
# beauty-reels-bot arena branch and applies it. Needs network to github.com/codeload only.
set -uo pipefail
ARENA_REPO="antonov89-gif/beauty-reels-bot"
ARENA_BRANCH="arena/756cdc9f-beauty-reels-bot"
TMP="$(mktemp -d)"
cd "$(git rev-parse --show-toplevel 2>/dev/null || pwd)" || exit 1
echo "target repo: $(git remote get-url origin 2>/dev/null)"
curl -fsSL "https://codeload.github.com/$ARENA_REPO/tar.gz/refs/heads/$ARENA_BRANCH" -o "$TMP/arena.tar.gz" \
  || { echo "FAIL: cannot download arena branch"; exit 1; }
tar -xzf "$TMP/arena.tar.gz" -C "$TMP" || { echo "FAIL: cannot extract"; exit 1; }
SRC="$(find "$TMP" -maxdepth 2 -type d -name transfer | head -n1)"
[ -n "$SRC" ] || { echo "FAIL: transfer/ not found in arena branch"; exit 1; }
mkdir -p transfer
cp -rn "$SRC"/. transfer/ 2>/dev/null || cp -r "$SRC"/. transfer/
echo "package in place: $(du -sh transfer | cut -f1)"
bash transfer/apply.sh "$@"
