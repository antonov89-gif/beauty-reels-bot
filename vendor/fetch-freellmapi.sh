#!/usr/bin/env bash
# Fetch and prepare the ORIGINAL FreeLLMAPI (MIT) at a pinned commit.
# Never overwrites an existing clone. Generates a LOCAL ENCRYPTION_KEY into a gitignored .env
# and never prints it. No provider keys are added and no paid call is made by this script.
set -euo pipefail
PINNED_COMMIT="${FREELLMAPI_COMMIT:-6a5705a844}"     # main HEAD 2026-11-29
UPSTREAM="https://github.com/tashfeenahmed/freellmapi.git"
DEST="${1:-vendor/freellmapi}"
cd "$(git rev-parse --show-toplevel)"

if [ -d "$DEST/.git" ]; then
  echo "already present: $DEST at $(git -C "$DEST" rev-parse --short HEAD) - NOT re-cloned"
else
  mkdir -p "$(dirname "$DEST")"
  git clone "$UPSTREAM" "$DEST"
  git -C "$DEST" checkout "$PINNED_COMMIT" 2>/dev/null || echo "note: pinned commit not fetched (shallow clone); HEAD kept"
fi

cd "$DEST"
echo "license: $(head -n 1 LICENSE)"
echo "server:  $(node -e "console.log(require('./server/package.json').name+' '+require('./server/package.json').version)")"
echo "engines: $(node -e "const e=require('./package.json').engines;console.log('node '+e.node+', npm '+e.npm)")  (local node $(node --version), npm $(npm --version))"

if [ ! -d node_modules ]; then
  echo "installing workspace dependencies (npm, free)..."
  npm install --no-audit --no-fund
fi

if [ ! -f .env ]; then
  node -e "const fs=require('fs'),c=require('crypto');fs.writeFileSync('.env','ENCRYPTION_KEY='+c.randomBytes(32).toString('hex')+'\nPORT=3001\n');fs.chmodSync('.env',0o600)"
  echo ".env created with a locally generated ENCRYPTION_KEY (value never printed, file gitignored)"
fi

echo
echo "known sandbox limitation: the native module better-sqlite3 cannot be built where GitHub release"
echo "assets / nodejs.org headers are unreachable (prebuild-install: 'unable to verify the first certificate')."
echo "On a normal host 'npm install' builds it and the server starts; alternatively: docker compose up -d"
echo
echo "start:   npm run dev -w server        # API + dashboard on http://127.0.0.1:3001"
echo "verify:  python3 ../../scripts/studio/freellmapi_ctl.py status"
echo "         python3 ../../scripts/studio/model_router.py health"
