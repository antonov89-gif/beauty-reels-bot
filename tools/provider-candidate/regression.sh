#!/usr/bin/env bash
set -euo pipefail
source_root="$1"
candidate="$2"
control="$3"
reports="$4"
baseline="$5"
extra="$6"
offline="$extra/tools/provider-candidate/offline.py"
export OPENCODE_DISABLE_AUTOUPDATE=1 OPENCODE_DISABLE_MODELS_FETCH=1
# Full upstream tests require their normal bundled plugin hooks. Network and
# provider credentials remain absent; binary fixtures set their own flags.
unset OPENCODE_DISABLE_DEFAULT_PLUGINS
mkdir -p "$reports"
status=0
run_suite() {
  local name="$1" directory="$2" limit="$3" rc=0
  shift 3
  (cd "$directory"; python3 "$offline" timeout "$limit" "$@") >"$reports/$name.log" 2>&1 || rc=$?
  python3 "$extra/tools/provider-candidate/record_suite.py" "$reports" "$name" "$rc"
  tail -n 16 "$reports/$name.log"
  if [ "$rc" != 0 ]; then status=1; fi
}
run_suite source-ui-diagnostic "$source_root" 180 python3 "$extra/tools/provider-candidate/ui_diagnostic.py" "$source_root" "$extra" "$reports"
run_suite opencode-typecheck "$source_root/packages/opencode" 180 bun typecheck
run_suite core-typecheck "$source_root/packages/core" 180 bun typecheck
run_suite current-controller-regressions "$extra" 300 python3 "$extra/tools/provider-candidate/controller_tests.py" "$extra" "$extra/.provider-controller-fixtures"
run_suite opencode-full "$source_root/packages/opencode" 900 bun test --preload "$extra/tools/provider-candidate/ui_assets_preload.ts" --timeout 30000 --max-concurrency 4 --only-failures --reporter=junit --reporter-outfile="$reports/opencode-full.xml" test
run_suite core-full "$source_root/packages/core" 600 bun test --timeout 30000 --max-concurrency 4 --only-failures --reporter=junit --reporter-outfile="$reports/core-full.xml" test
run_suite compiled-candidate "$source_root" 300 python3 "$extra/tools/provider-candidate/binary_regression.py" "$control" "$candidate" "$baseline" "$extra" "$reports"
test "$status" = 0
