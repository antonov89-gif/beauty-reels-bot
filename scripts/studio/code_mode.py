#!/usr/bin/env python3
"""Code Mode: sandboxed batch executor for tool calls.
- Runs multiple tool calls in one step, filters large outputs, measures context savings.
- Safety: allowlist of commands, no secrets in logs, timeouts, output caps.
- This is a REAL executor (subprocess + filtering), not a text skill.
Usage: code_mode.py --plan plan.json  (plan: [{"name":..., "cmd":[...], "max_chars":2000}])"""
import argparse, json, subprocess, sys, time
from pathlib import Path

ALLOW = {"python3", "git", "ls", "cat", "grep", "wc", "head", "tail", "echo", "pwd"}
SECRET_RE = __import__("re").compile(r"(sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,}|password\s*=\s*\S+)", __import__("re").I)

def run_step(step: dict) -> dict:
    cmd = step["cmd"]
    if cmd[0] not in ALLOW:
        return {"name": step.get("name", cmd[0]), "verdict": "BLOCKED",
                "reason": f"command {cmd[0]} not in allowlist {sorted(ALLOW)}"}
    t0 = time.time()
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=step.get("timeout", 30))
        out = (r.stdout + r.stderr)
        raw_len = len(out)
        capped = out[: step.get("max_chars", 2000)]
        # secret scrub (never log secrets)
        capped = SECRET_RE.sub("[REDACTED]", capped)
        return {"name": step.get("name", " ".join(cmd)), "verdict": "PASS" if r.returncode == 0 else "FAIL",
                "returncode": r.returncode, "raw_chars": raw_len, "kept_chars": len(capped),
                "saved_chars": raw_len - len(capped), "elapsed_s": round(time.time() - t0, 3),
                "output": capped}
    except subprocess.TimeoutExpired:
        return {"name": step.get("name", " ".join(cmd)), "verdict": "FAIL", "reason": "timeout"}

def verdict_of(steps: list[dict]) -> str:
    """PASS only when every step passed. A safety BLOCK is reported as BLOCKED, not FAIL."""
    vs = [s["verdict"] for s in steps]
    if all(v == "PASS" for v in vs):
        return "PASS"
    if any(v == "FAIL" for v in vs):
        return "FAIL"
    if any(v == "BLOCKED" for v in vs):
        return "BLOCKED"
    return "FAIL"


def run_plan(plan: list[dict]) -> dict:
    steps = [run_step(s) for s in plan]
    raw = sum(s.get("raw_chars", 0) for s in steps)
    kept = sum(s.get("kept_chars", 0) for s in steps)
    return {"steps": steps, "raw_chars": raw, "kept_chars": kept,
            "saved_chars": raw - kept,
            "savings_pct": round((raw - kept) / raw * 100, 1) if raw else 0.0,
            "verdict": verdict_of(steps)}

def main() -> int:
    ap = argparse.ArgumentParser(description="Code Mode executor")
    ap.add_argument("--plan", required=True)
    args = ap.parse_args()
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    r = run_plan(plan)
    print(json.dumps(r, ensure_ascii=False, indent=2))
    return 0 if r["verdict"] == "PASS" else 1

if __name__ == "__main__":
    sys.exit(main())
