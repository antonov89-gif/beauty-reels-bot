#!/usr/bin/env bash
# UNIFIED CONTENT FACTORY V8.0 — safe applier. Run INSIDE youtube-content-factory (Kimi base).
# Guarantees: no new repo, no deletions, no auth changes, no paid calls, Kimi base wins conflicts.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
BRANCH="${1:-unified-content-factory-v8}"
cd "$ROOT" || exit 1

say(){ printf '\n=== %s ===\n' "$1"; }
fail(){ printf 'FAIL: %s\n' "$1"; exit 1; }

say "0. Repo identity check"
REMOTE="$(git remote get-url origin 2>/dev/null || echo none)"
case "$REMOTE" in
  *youtube-content-factory*) echo "OK: inside Kimi base ($REMOTE)";;
  *) fail "This applier must run inside youtube-content-factory. Detected: $REMOTE";;
esac
command -v python3 >/dev/null || fail "python3 missing"

say "1. Working branch (no history rewrite, no force-push)"
git rev-parse --abbrev-ref HEAD >/dev/null 2>&1 || fail "not a git repo"
CUR="$(git rev-parse --abbrev-ref HEAD)"
echo "current branch: $CUR"
if git show-ref --verify --quiet "refs/heads/$BRANCH"; then
  echo "branch $BRANCH already exists -> checking out (no reset)"
  git checkout "$BRANCH" || fail "checkout failed"
else
  git checkout -b "$BRANCH" || fail "branch creation failed"
fi
mkdir -p .arena-backup
tar -czf ".arena-backup/pre-apply-$(date -u +%Y%m%dT%H%M%SZ).tar.gz" \
  --exclude=.git --exclude=node_modules --exclude=__pycache__ . 2>/dev/null || echo "backup tar warning (continuing)"
echo "backup written to .arena-backup/"

say "1b. Ignore rules (append-only, idempotent) — keeps the AGPL upstream tree, backups, media and secrets out of git"
python3 scripts/studio/ignore_rules.py 2>/dev/null || python3 "$HERE/../scripts/studio/ignore_rules.py" || \
  echo "WARN: ignore guard unavailable at this step (it runs again after the patch is applied)"

say "2. Apply additive patch (Arena V6/V7/V8 studio layer)"
PATCH="$HERE/arena-additive.patch"
[ -f "$PATCH" ] || fail "missing $PATCH"
if git apply --check "$PATCH" 2>/dev/null; then
  git apply "$PATCH" && echo "OK: patch applied cleanly" || fail "git apply failed"
else
  echo "Some paths already exist in the factory -> applying with --exclude of existing paths"
  EXISTING="$(git apply --numstat "$PATCH" 2>/dev/null | awk '{print $3}' | while read -r f; do [ -e "$f" ] && echo "$f"; done)"
  if [ -n "$EXISTING" ]; then
    echo "$EXISTING" | sed 's/^/--exclude=/' > /tmp/arena-excludes.txt
    echo "kept factory versions of: $(wc -l < /tmp/arena-excludes.txt) paths (sidecars in transfer/shared-merge/)"
    git apply $(cat /tmp/arena-excludes.txt | tr '\n' ' ') "$PATCH" && echo "OK: patch applied with excludes" || fail "git apply with excludes failed"
  else
    fail "patch check failed and no existing paths detected — inspect manually"
  fi
fi

python3 scripts/studio/ignore_rules.py || fail "ignore guard failed"
python3 scripts/studio/ignore_rules.py --check || fail "ignore rules incomplete"

say "2b. Install king project's original 33 skills + 6 agents + preflight hook (copy-if-absent, never overwrite)"
KX="$HERE/king-export/.claude"
if [ -d "$KX/skills" ]; then
  n=0; s=0
  for d in "$KX"/skills/*/; do
    name="$(basename "$d")"
    if [ -e ".claude/skills/$name/SKILL.md" ]; then s=$((s+1)); else
      mkdir -p ".claude/skills/$name" && cp "$d/SKILL.md" ".claude/skills/$name/SKILL.md" && n=$((n+1))
    fi
  done
  echo "king skills: installed=$n skipped_existing=$s"
fi
[ -d "$KX/agents" ] && for f in "$KX"/agents/*.md; do
  [ -e ".claude/agents/$(basename "$f")" ] || { mkdir -p .claude/agents; cp "$f" .claude/agents/; echo "agent installed: $(basename "$f")"; }
done
[ -f "$KX/hooks/require_preflight.py" ] && { [ -e ".claude/hooks/require_preflight.py" ] || { mkdir -p .claude/hooks; cp "$KX/hooks/require_preflight.py" .claude/hooks/; echo "hook installed: require_preflight.py"; }; }

say "3. Merge shared registries non-destructively (Kimi base wins conflicts)"
python3 scripts/studio/merge_json.py --target .mcp.json --source transfer/shared-merge/mcp.arena.json --dry-run || true
python3 scripts/studio/merge_json.py --target GLOBAL_SKILL_REGISTRY.json --source transfer/shared-merge/skill-registry.arena.json || true
python3 scripts/studio/merge_json.py --target TOOL_STATUS.json --source transfer/shared-merge/tool-status.arena.json || true

say "4. SessionStart hook (auth untouched)"
python3 scripts/studio/merge_settings.py --target .claude/settings.json --dry-run || true
python3 scripts/studio/merge_settings.py --target .claude/settings.json || true

say "5. Skill union (Arena 20 + king 33, merged by function)"
python3 scripts/studio/skill_union.py --write SKILL_UNION.json || fail "skill union failed"
python3 scripts/studio/autoactivate.py --build || fail "autoactivate build failed"
python3 scripts/studio/autoactivate.py --session-start || fail "session start failed"

say "5b. Register arena assets (SHA-256) for recovery — foreign ASSETS.json keys are preserved"
python3 scripts/studio/memory_unified.py register-all || true
python3 scripts/studio/memory_unified.py verify-assets || true

say "6. Recovery report (verify-only, no installs)"
python3 scripts/studio/recover.py --report || true

say "6c. Tool integration check (six tools + Kimi components, zero reinstalls)"
python3 scripts/studio/integration.py || true
if [ "${FETCH_OPENMONTAGE:-0}" = "1" ] && [ -f vendor/fetch-openmontage.sh ]; then
  echo "FETCH_OPENMONTAGE=1 -> fetching the ORIGINAL OpenMontage at the pinned commit (163 MB, gitignored)"
  bash vendor/fetch-openmontage.sh || echo "OpenMontage fetch failed (continuing; adapter will report NOT INSTALLED)"
else
  echo "OpenMontage not fetched (set FETCH_OPENMONTAGE=1 to fetch the original upstream tree)"
  python3 scripts/studio/openmontage.py status || true
fi

say "6d. Joint end-to-end system check on real media (no paid calls)"
python3 scripts/studio/system_check.py --brief --workdir /tmp/factory-system-check || echo "system check reported gaps (see SYSTEM_CHECK.json)"

say "7. Tests"
python3 -m unittest discover -s tests -q || fail "tests failed"

say "8. Deletion guard"
DELETED="$(git status --porcelain | grep -c '^ D' || true)"
[ "$DELETED" = "0" ] || fail "deletions detected: $DELETED (forbidden)"
echo "OK: no deletions"

say "DONE"
echo "Review with: git status; git diff --stat"
echo "Then commit yourself (applier never commits or pushes):"
echo "  git add -A && git commit -m 'UNIFIED CONTENT FACTORY V8.0: Arena layer merged into Kimi base'"
