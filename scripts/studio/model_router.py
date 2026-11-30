#!/usr/bin/env python3
"""Model Router for FreeLLMAPI (OpenAI-compatible /v1 at 127.0.0.1:3001).
- Health check, complexity-based selection, fallback, token/cost logging, loop guard.
- If server unreachable → NOT VERIFIED (never fakes a model call).
- Never sends secrets; logs contain no keys. Stdlib only (urllib).
Usage: model_router.py health | route --task "..." | call --task "..." --prompt "..." """
import argparse, json, sys, time, urllib.request, urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = "http://127.0.0.1:3001/v1"
LOG = ROOT / "model_usage.jsonl"

COMPLEXITY = [
    ("simple", ["translate", "format", "rename", "summarize short", "fix typo"]),
    ("medium", ["script", "storyboard", "prompt", "analyze", "compare", "review"]),
    ("complex", ["architecture", "pipeline", "refactor", "debug", "spec", "plan"]),
]

def classify(task: str) -> str:
    t = task.lower()
    for level, kws in reversed(COMPLEXITY):
        if any(k in t for k in kws):
            return level
    return "medium"

def health(timeout: float = 3.0) -> dict:
    try:
        with urllib.request.urlopen(BASE + "/models", timeout=timeout) as r:
            data = json.loads(r.read().decode())
        return {"available": True, "models": [m.get("id") for m in data.get("data", [])][:20]}
    except Exception as e:
        return {"available": False, "reason": f"{type(e).__name__}: {str(e)[:150]}",
                "hint": "start FreeLLMAPI (bin/start-freellmapi.sh on factory host) or run install_tools.sh"}

def route(task: str) -> dict:
    level = classify(task)
    h = health()
    # Free models for simple tasks; stronger for complex (names resolved by server /v1/models)
    pref = {"simple": "free/fast", "medium": "balanced", "complex": "strongest available"}[level]
    return {"task": task, "complexity": level, "preferred": pref,
            "server": h, "verdict": "READY" if h["available"] else "NOT VERIFIED"}

def log_usage(entry: dict) -> None:
    entry["ts"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")

def call(task: str, prompt: str, model: str = "", max_retries: int = 2) -> dict:
    """Call FreeLLMAPI /v1/chat/completions with fallback + loop guard (max_retries)."""
    h = health()
    if not h["available"]:
        return {"verdict": "NOT VERIFIED", "reason": "FreeLLMAPI server unreachable", "health": h}
    models = [m for m in (h.get("models") or []) if m]
    if not models and not model:
        return {"verdict": "NOT VERIFIED", "reason": "server up but /v1/models returned no model ids"}
    last_err = None
    for attempt in range(max_retries + 1):
        m = model or models[min(attempt, len(models) - 1)]
        body = json.dumps({"model": m, "messages": [{"role": "user", "content": prompt}],
                           "max_tokens": 512}).encode()
        req = urllib.request.Request(BASE + "/chat/completions", data=body,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read().decode())
            usage = data.get("usage", {})
            log_usage({"task": task, "model": m, "attempt": attempt,
                       "prompt_tokens": usage.get("prompt_tokens"),
                       "completion_tokens": usage.get("completion_tokens"),
                       "cost_usd": 0.0, "free_tier": True})
            return {"verdict": "PASS", "model": m, "attempt": attempt,
                    "text": data["choices"][0]["message"]["content"][:2000], "usage": usage}
        except Exception as e:
            last_err = f"{type(e).__name__}: {str(e)[:150]}"
    return {"verdict": "FAIL", "reason": f"all {max_retries+1} attempts failed: {last_err}"}

def main() -> int:
    ap = argparse.ArgumentParser(description="FreeLLMAPI model router")
    ap.add_argument("cmd", choices=["health", "route", "call"])
    ap.add_argument("--task", default=""); ap.add_argument("--prompt", default="")
    ap.add_argument("--model", default="")
    args = ap.parse_args()
    if args.cmd == "health":
        print(json.dumps(health(), ensure_ascii=False, indent=2))
    elif args.cmd == "route":
        print(json.dumps(route(args.task), ensure_ascii=False, indent=2))
    else:
        print(json.dumps(call(args.task, args.prompt, args.model), ensure_ascii=False, indent=2))
    return 0

if __name__ == "__main__":
    sys.exit(main())
