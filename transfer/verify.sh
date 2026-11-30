#!/usr/bin/env bash
# Post-apply verification. Honest statuses only: anything not proven = NOT VERIFIED.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
P=0; F=0
chk(){ if eval "$2" >/dev/null 2>&1; then echo "PASS  $1"; P=$((P+1)); else echo "FAIL  $1"; F=$((F+1)); fi; }
chk "skill union file"            "test -s SKILL_UNION.json"
chk "union covers 33 king skills" "python3 -c \"import json;d=json.load(open('SKILL_UNION.json'));import sys;sys.exit(0 if d['counts']['king_skills']>=33 and not d['missing_paths'] else 1)\""
chk "autoactivate rules"          "python3 -c \"import json;d=json.load(open('AUTOACTIVATE.json'));import sys;sys.exit(0 if len(d['rules'])>=10 else 1)\""
chk "session start brief"         "test -s SESSION_START.md"
chk "recovery manifest"           "python3 -c \"import json;d=json.load(open('COMPONENT_MANIFEST.json'));import sys;sys.exit(0 if len(d['components'])>=10 else 1)\""
chk "recovery report generated"   "test -s RECOVERY_REPORT.json"
chk "kimi memory engine intact"   "python3 -c \"import pathlib,sys;sys.exit(0 if (pathlib.Path('scripts/memory_engine.py').exists() or pathlib.Path('scripts/context_mode_store.py').exists()) else 1)\" || test -s scripts/studio/memory_unified.py"
chk "assets registry"             "python3 scripts/studio/memory_unified.py verify-assets"
chk "simcraft vendored"           "test -s .agents/skills/reverse-video/vendor/simcraft/scripts/analyze.py"
chk "spec kit wrapper"            "python3 scripts/studio/spec_kit.py check"
chk "code mode safety"            "python3 -c \"import sys;sys.path.insert(0,'scripts/studio');import code_mode;sys.exit(0 if code_mode.run_step({'cmd':['rm','-rf','/']})['verdict']=='BLOCKED' else 1)\""
chk "model router honesty"        "python3 scripts/studio/model_router.py health"
chk "unit tests"                  "python3 -m unittest discover -s tests -q"
# tests/ holds SYNTHETIC key fixtures used to prove redaction works; they are checked separately below.
chk "no secrets in tracked files" "! git grep -nE 'sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,}' -- . ':!transfer' ':!docs' ':!tests'"
chk "test key fixtures synthetic" "! git grep -hE 'sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,}' -- tests | grep -v 'sk-ABCDEFGHIJKLMNOP'"
chk "tool integration registry"   "python3 -c \"import json;d=json.load(open('TOOL_INTEGRATION.json'));import sys;sys.exit(0 if len(d['tools'])>=6 and all(t.get('license') and t.get('verified') for t in d['tools']) else 1)\""
chk "integration check runs"      "python3 scripts/studio/integration.py --only code-mode,spec-kit"
chk "openmontage adapter honest"  "python3 scripts/studio/openmontage.py status"
chk "system check semantics"      "python3 -c \"import sys;sys.path.insert(0,'scripts/studio');import system_check as sc;sys.exit(0 if sc.stage('x',lambda:{'a':1})['verdict']=='UNKNOWN' else 1)\""
chk "ignore rules complete"       "python3 scripts/studio/ignore_rules.py --check"
chk "AGPL upstream tree ignored"  "test ! -d vendor/openmontage || git check-ignore -q vendor/openmontage/Makefile"
chk "freellmapi controller honest" "python3 -c \"import sys,json;sys.path.insert(0,'scripts/studio');import freellmapi_ctl as f;d=f.doctor();sys.exit(0 if d['verdict'] in ('PASS','BLOCKED','NOT INSTALLED') else 1)\""
chk "freellmapi key never tracked" "! git ls-files | grep -E '(^|/)\\.env$'"
chk "opencode skill route"        "python3 scripts/studio/opencode_skills.py status"
chk "recovery knows externals"    "python3 -c \"import sys,json;sys.path.insert(0,'scripts/studio');import recover as r;m=json.load(open('COMPONENT_MANIFEST.json'));c={x['id']:x for x in m['components']};sys.exit(0 if r.is_external(c['rtk']) and c['rtk']['verify']==['rtk','gain'] and r.fetch_script(c['rtk']) else 1)\""
chk "install string not argv"     "python3 -c \"import sys;sys.path.insert(0,'scripts/studio');import recover as r;a,m=r.install_cmd({'install':'curl -fsSL x | sh'});sys.exit(0 if a is None and m=='curl -fsSL x | sh' else 1)\""
chk "memory index derived"        "python3 -c \"import sys,json;sys.path.insert(0,'scripts/studio');import memory_unified as mu;p=mu.default_paths();sys.exit(0 if len(p)>=20 and 'scripts/studio/freellmapi_ctl.py' in p else 1)\""
chk "no deletions vs HEAD"        "test \"$(git status --porcelain | grep -c '^ D')\" = 0"
echo; echo "verify: $P PASS / $F FAIL"
[ "$F" = "0" ] || exit 1
