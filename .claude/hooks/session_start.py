#!/usr/bin/env python3
"""SessionStart hook (portable): injects a compact, secret-free session brief so every new session
auto-activates the right skills. Works in Claude Code; other agents can run it directly.
Never prints keys, tokens, or auth config. Exit 0 always (a hook must not break a session)."""
import json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

def main() -> int:
    lines = []
    try:
        lines.append(f"# Session brief ({ROOT.name})")
        ss = ROOT / "SESSION_START.md"
        if not ss.exists():
            subprocess.run([sys.executable, str(ROOT / "scripts" / "studio" / "autoactivate.py"), "--session-start"],
                           capture_output=True, text=True, timeout=300, cwd=ROOT)
        if ss.exists():
            body = ss.read_text(encoding="utf-8")
            lines.append(body[:3500])
        rec = ROOT / "RECOVERY_REPORT.json"
        if rec.exists():
            rep = json.loads(rec.read_text(encoding="utf-8"))
            missing = [c["id"] for c in rep.get("components", []) if not c.get("present")]
            lines.append(f"Missing components: {', '.join(missing) or 'none'} "
                         f"(recover: python3 scripts/studio/recover.py --restore)")
        lines.append("Activate skills: python3 scripts/studio/autoactivate.py --match \"<task>\"")
    except Exception as e:
        lines.append(f"session brief unavailable: {type(e).__name__}")
    ctx = "\n".join(lines)
    try:
        json.load(sys.stdin)
    except Exception:
        pass
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": ctx}}))
    return 0

if __name__ == "__main__":
    sys.exit(main())
