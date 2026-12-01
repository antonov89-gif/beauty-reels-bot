#!/usr/bin/env python3
"""Automatic skill activation for every new session (Arena / Kimi / Codex / Claude Code / OpenCode).
Builds AUTOACTIVATE.json (trigger -> skills), matches a task text, and writes SESSION_START.md.
Skills are activated by FUNCTION using SKILL_UNION.json (one canonical per function, no duplicates).
Usage:
  python3 scripts/studio/autoactivate.py --build
  python3 scripts/studio/autoactivate.py --match "разбери это видео по DNA"
  python3 scripts/studio/autoactivate.py --session-start
"""
import argparse, json, re, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UNION = ROOT / "SKILL_UNION.json"
OUT = ROOT / "AUTOACTIVATE.json"
SESSION = ROOT / "SESSION_START.md"

TRIGGERS = [
    ("session_start", r"\b(new session|новая сессия|resume|продолжи|bootstrap|восстанови)\b",
     ["master-orchestrator", "skill-router", "context-engineering", "unified-memory"], "always"),
    ("video_analysis", r"(youtu\.be|youtube\.com|shorts|tiktok|разбери по dna|dna|reverse engineer|break ?down|how was this edited|shot list|ремейк|remake)",
     ["video-dna-analyzer", "youtube-cinematic-dna", "channel-style-dna", "reverse-video"], None),
    ("video_production", r"(сгенерируй|собери|сделай видео|эпизод|episode|render|сборка|монтаж|assemble|b-?roll|motion graphics)",
     ["master-orchestrator", "script-director", "image-video-generation", "studio-2d", "studio-3d", "editing-sound"], None),
    ("voice", r"(голос|озвучк|voice|tts|elevenlabs|липсинк|lipsync|субтитр|subtitle|srt|перевод аудио)",
     ["voice-lipsync", "script-director"], None),
    ("color", r"(цвет|грейд|grading|lut|экспозиц|exposure|white balance|баланс белого|вектороскоп|waveform)",
     ["color-grading", "self-improvement"], None),
    ("pre_publish", r"(перед публикацией|финал|final check|publish|загрузк|upload|постинг|pre-?publish|аудит канала)",
     ["authenticity-check", "youtube-growth-engine", "pipeline-gate"], "mandatory"),
    ("spec", r"(спека|spec|конституция|constitution|план работ|task breakdown|архитектур|architecture|крупн|big change|sdd)",
     ["spec-driven-development", "planning-and-task-breakdown", "source-driven-development", "documentation-and-adrs"], None),
    ("context_memory", r"(контекст|context|память|memory|граф|graph|graphify|компакт|compact|token budget|экономия токенов|session state|as ?sets|reuse)",
     ["context-engineering", "unified-memory", "graphify-memory", "token-economy"], None),
    ("model_economy", r"(модел|model|роутер|router|freellmapi|стоимост|cost|лимит|limit|кредит|credit|fallback|retry)",
     ["model-routing"], None),
    ("execution_batch", r"(батч|batch|много вызовов|tool calls|code mode|фильтр вывода|filter output|sandbox exec)",
     ["code-mode"], None),
    ("quality_fix", r"(упало|fail|ошибк|error|баг|bug|регресс|regression|self-?improve|почини|fix|degrad)",
     ["self-improvement", "debugging-and-error-recovery", "doubt-driven-development"], None),
    ("engineering", r"(код|code|рефакторинг|refactor|тест|test|review|ci/cd|api|security|frontend|performance|observability|git)",
     ["incremental-implementation", "test-driven-development", "code-review-and-quality", "git-workflow-and-versioning"], None),
    ("idea", r"(идея|idea|концепт|concept|brainstorm|сценарий|script|сторител|story)",
     ["idea-refine", "script-director", "planning-and-task-breakdown"], None),
    ("recovery", r"(не хватает|missing|восстанови компонент|recover|reinstall|не установлено|not installed|зависимост|dependenc|license|лиценз|version|верси|provenance)",
     ["tool-integration", "unified-memory", "model-routing"], None),
    ("production_engine", r"(openmontage|montage|монтажн\s*систем|backlot|playbook|плейбук|pipeline_def|clip[- ]factory|documentary montage|talking[- ]head|avatar spokesperson|localization dub|render demo|hyperframes)",
     ["video-production-system", "master-orchestrator", "studio-2d"], None),
    ("tool_integration", r"(spec[- ]kit|speckit|specify|graphify|simcraft|reverse engineer|freellmapi|code mode|интеграц|integration|инструмент|tool status|component manifest)",
     ["tool-integration", "model-routing", "reverse-video", "code-mode"], None),
    ("system_check", r"(системн|system check|end[- ]to[- ]end|совместн|joint test|проверь систему|прогон|smoke)",
     ["tool-integration", "authenticity-check", "self-improvement"], None),
    ("skill_discovery", r"(find skills|find a skill|search skills|discover skills|найди скилл|поиск навыков|найди навык)", ["find-skills"], None),
    ("minimal_engineering", r"(ponytail|refactor|simplify code|code review|рефакторинг|оптимизация кода|исправь код|программирование)", ["ponytail"], None),
    ("interface_refinement", r"(unslop|redesign dashboard|ui design|дизайн интерфейса|редизайн сайта|дизайн дашборда)", ["unslop"], None),
    ("public_research", r"(agent reach|agent-reach|youtube transcript|research competitors|исследование конкурентов|субтитры youtube|поиск трендов)", ["agent-reach"], None),
]

def build() -> dict:
    if not UNION.exists():
        subprocess.run([sys.executable, str(ROOT / "scripts" / "studio" / "skill_union.py")], check=False, cwd=ROOT)
    union = json.loads(UNION.read_text(encoding="utf-8")) if UNION.exists() else {"domains": {}}
    # name -> canonical path resolution via union (keeps ONE implementation per function)
    name2path = {}
    for dom, d in union.get("domains", {}).items():
        c = d["canonical"]
        name2path[c["name"]] = c["path"] or f".agents/skills/{c['name']}/SKILL.md"
        for m in d.get("merged_duplicates", []):
            name2path.setdefault(m["name"], m["path"] or f".agents/skills/{m['name']}/SKILL.md")
    rules = [{"trigger": t, "pattern": p, "skills": [{"name": s, "path": name2path.get(s, f".agents/skills/{s}/SKILL.md")} for s in sk],
              "mode": mode or "on-match"} for t, p, sk, mode in TRIGGERS]
    data = {"version": "8.1.0", "deterministic": True,
            "how_it_works": "match user/task text against patterns; activate canonical skill of each matched function; lazy-load SKILL.md only for activated skills (Progressive Disclosure)",
            "always_on": ["session_start"], "mandatory_gates": ["pre_publish -> authenticity-check"],
            "rules": rules}
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data

def match(text: str) -> list[dict]:
    data = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else build()
    hits = []
    for r in data["rules"]:
        if re.search(r["pattern"], text, re.I):
            hits.append({"trigger": r["trigger"], "mode": r["mode"], "skills": [s["name"] for s in r["skills"]]})
    return hits

def session_start() -> dict:
    """Write SESSION_START.md: environment truth + activated skills + recovery report (no installs)."""
    data = build()
    rec = {"summary": {}, "missing": []}
    try:
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / "studio" / "recover.py"), "--report"],
                           capture_output=True, text=True, timeout=120, cwd=ROOT)
        if r.returncode == 0:
            rep = json.loads(r.stdout)
            rec = {"summary": rep["summary"],
                   "missing": [c["id"] for c in rep["components"] if not c["present"]]}
    except Exception as e:
        rec["summary"] = {"error": f"{type(e).__name__}: {e}"}
    tests = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                           capture_output=True, text=True, timeout=300, cwd=ROOT)
    tline = (tests.stderr or tests.stdout).strip().splitlines()[-1] if (tests.stderr or tests.stdout) else "?"
    ok = tests.returncode == 0
    always = [s["name"] for r in data["rules"] if r["mode"] == "always" for s in r["skills"]]
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    md = f"""# SESSION START — Unified Content Factory (auto-generated)

Generated: {now} · Union: SKILL_UNION.json · Triggers: AUTOACTIVATE.json

## Always-active skills (every new session)
{chr(10).join('- ' + a for a in always)}

## Mandatory gate
- Before ANY publish/upload: `authenticity-check` (king rule, non-negotiable).

## Environment truth (recover --report, no installs performed)
- components present: {rec['summary'].get('present', '?')} · missing: {rec['summary'].get('missing', '?')}
- missing ids: {', '.join(rec['missing']) or 'none'}
- tests: {tline} ({'PASS' if ok else 'FAIL'})

## How auto-activation works here
1. On each new session read this file + `AGENTS.md`.
2. Match the task text with `python3 scripts/studio/autoactivate.py --match "<task>"`.
3. Lazy-load ONLY the returned SKILL.md files (Progressive Disclosure — context economy).
4. Run `python3 scripts/studio/recover.py --report` when a component is missing; restore via
   `--restore` (vendor/cache/patch first). Pinned install only with `--allow-install`.

## Standing rules (unchanged)
No new repo · no deletions · no auth changes · no paid spend without explicit per-call permission ·
no publishing without permission · no AI-content upload without authenticity-check · label AI visuals/voice ·
never print/commit keys · anything unverified = NOT VERIFIED, never PASS.
"""
    SESSION.write_text(md, encoding="utf-8")
    return {"verdict": "PASS" if ok else "FAIL", "session_start": str(SESSION.relative_to(ROOT)),
            "always_active": always, "env": rec, "tests": tline}

def main() -> int:
    ap = argparse.ArgumentParser(description="Auto-activation of skills")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--match", default="")
    ap.add_argument("--session-start", action="store_true")
    args = ap.parse_args()
    if args.session_start:
        print(json.dumps(session_start(), ensure_ascii=False, indent=2))
    elif args.match:
        print(json.dumps(match(args.match), ensure_ascii=False, indent=2))
    else:
        d = build()
        print(json.dumps({"rules": len(d["rules"]), "always_on": d["always_on"],
                          "mandatory_gates": d["mandatory_gates"]}, ensure_ascii=False, indent=2))
    return 0

if __name__ == "__main__":
    sys.exit(main())
