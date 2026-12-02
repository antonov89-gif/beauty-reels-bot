#!/usr/bin/env bash
set -euo pipefail
umask 077

review="$(cd "$(dirname "$0")/.." && pwd)"
output="$(realpath -m "${1:?Pass the package output directory}")"
work="$(mktemp -d)"
trap 'rm -rf -- "$work"' EXIT
mkdir -p "$output" "$work/home"

upstream=f4e363c8295fa90a03dddc451882fffe8fbce357
archive_sha=47734e08968b30cc22a0bffb6d9feeed76ad4aa743213a12122040392d09a057
stock_sha=aab0a58cd7fc5a1f17495b76c08e79989d331653d8b63156aca2f6e9e36d1173
catalog_sha=5645afa335b00c0329a7779c71ca216ccb33c2af71d1c39f74740158ddd6aa08
bun_sha=10702245766b225e70bbf6235fd6b47214fd94b4760d00ffaed8ab0df57ac235
lock_sha=3dcba6333708d2829ac29e550aebf117ce90dbec187c63e55c2190330ea80487
release=https://github.com/anomalyco/opencode/releases/download/v1.19.6/opencode-linux-x64.tar.gz
patch="$review/patches/opencode-v1.19.6-interrupted-instance-cache.patch"

verify() { printf '%s  %s\n' "$1" "$2" | sha256sum --check; }
test "$(uname -m)" = x86_64
curl --fail --silent --show-error --location --retry 2 --max-time 180 "$release" -o "$work/stock.tar.gz"
verify "$archive_sha" "$work/stock.tar.gz"
tar -xzf "$work/stock.tar.gz" -C "$work" opencode
verify "$stock_sha" "$work/opencode"
test "$("$work/opencode" --version)" = 1.19.6

export HOME="$work/home" BUN_INSTALL_CACHE_DIR="$work/bun-cache" CI=1 PYTHONDONTWRITEBYTECODE=1
npm pack --quiet --ignore-scripts --pack-destination "$work" @oven/bun-linux-x64@1.4.4
tar -xzf "$work/oven-bun-linux-x64-1.4.4.tgz" -C "$work" package/bin/bun
verify "$bun_sha" "$work/package/bin/bun"
export PATH="$work/package/bin:$PATH"
test "$(bun --version)" = 1.4.4

git -c advice.detachedHead=false clone --quiet --depth 1 --branch v1.19.6 https://github.com/anomalyco/opencode.git "$work/source"
cd "$work/source"
test "$(git rev-parse HEAD)" = "$upstream"
verify "$lock_sha" bun.lock
git apply --check "$patch"
git apply "$patch"
pty_patch="$review/patches/opencode-v1.19.6-pty-lazy-list.patch"
git apply --check "$pty_patch"
git apply "$pty_patch"
bun install --frozen-lockfile
acorn="$PWD/node_modules/.bun/acorn@8.15.0/node_modules/acorn/dist/acorn.mjs"
node "$review/scripts/extract-opencode-models.mjs" "$work/opencode" "$acorn" "$work/stock-catalog.json"
verify "$catalog_sha" "$work/stock-catalog.json"
env -u OPENCODE_RELEASE -u OPENCODE_BUMP OPENCODE_CHANNEL=latest OPENCODE_VERSION=1.19.6 \
  MODELS_DEV_API_JSON="$work/stock-catalog.json" bun packages/opencode/script/build.ts --single --skip-install \
  > "$work/build.log" 2>&1 || { tail -n 60 "$work/build.log"; exit 1; }
candidate="$PWD/packages/opencode/dist/opencode-linux-x64/bin/opencode"
test "$("$candidate" --version)" = 1.19.6
node "$review/scripts/extract-opencode-models.mjs" "$candidate" "$acorn" "$work/candidate-catalog.json"
cmp "$work/stock-catalog.json" "$work/candidate-catalog.json"
echo "Embedded offline catalog matches the official executable byte for byte after canonical extraction."

python3 -m unittest discover -s "$review/tests" -p 'opencode_*.py' -v
cp "$review/tests/opencode_interrupt_cache.mjs" packages/opencode/.opencode-interrupt-repro.mjs
node packages/opencode/.opencode-interrupt-repro.mjs
python3 "$review/tests/opencode_pty_lazy_list.py" "$candidate"
python3 "$review/tests/opencode_real_shell_stability.py" "$work/opencode" --candidate "$candidate" --http-only
(
  cd packages/opencode
  OPENCODE_DISABLE_AUTOUPDATE=1 OPENCODE_DISABLE_MODELS_FETCH=1 OPENCODE_DISABLE_DEFAULT_PLUGINS=1 \
    bun test --timeout 20000 test/effect/instance-state.test.ts test/server/httpapi-authorization.test.ts \
    test/server/httpapi-instance-route-auth.test.ts test/server/httpapi-event.test.ts \
    test/server/httpapi-session.test.ts test/server/httpapi-promptasync-context.test.ts test/server/httpapi-mcp.test.ts
)

install -m 0755 "$candidate" "$output/opencode"
cp "$work/source/LICENSE" "$output/LICENSE"
cd "$output"
sha256sum opencode > SHA256SUMS
jq -n \
  --arg version "1.19.6" --arg target "linux-x64-glibc" --arg upstream "$upstream" \
  --arg review "$(git -C "$review" rev-parse HEAD)" --arg workflow_run "${GITHUB_RUN_ID:-local}" \
  --arg workflow_ref "${GITHUB_WORKFLOW_REF:-local}" --arg node "$(node --version)" --arg bun "$(bun --version)" \
  --arg archive_url "$release" --arg archive_sha "$archive_sha" --arg stock_sha "$stock_sha" \
  --arg bun_sha "$bun_sha" --arg lock_sha "$lock_sha" --arg catalog "$catalog_sha" \
  --arg pty_patch "$(sha256sum "$pty_patch" | cut -d' ' -f1)" \
  --arg patch "$(sha256sum "$patch" | cut -d' ' -f1)" --arg candidate "$(cut -d' ' -f1 SHA256SUMS)" \
  '{version:$version,target:$target,upstream_commit:$upstream,review_commit:$review,
    workflow_run:$workflow_run,workflow_ref:$workflow_ref,node_version:$node,bun_version:$bun,bun_sha256:$bun_sha,
    bun_lock_sha256:$lock_sha,upstream_archive_url:$archive_url,upstream_archive_sha256:$archive_sha,
    upstream_binary_sha256:$stock_sha,offline_catalog_sha256:$catalog,patch_sha256:$patch,pty_patch_sha256:$pty_patch,control_package_run:"46925470245",binary_sha256:$candidate}' \
  > provenance.json
cat SHA256SUMS
