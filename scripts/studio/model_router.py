#!/usr/bin/env python3
"""Evidence-based advisory routing. Live calls fail closed pending a trusted cost boundary.

Existing FreeLLMAPI and OpenCode configuration are never modified. A local
health response or catalog price is not evidence of no-charge dispatch.
"""
import argparse
import json
import math
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = "http://127.0.0.1:3001/v1"

# Compatibility only: legacy callers use this for display, never authorization.
COMPLEXITY = [
    ("simple", ["translate", "format", "rename", "summarize short", "fix typo"]),
    ("medium", ["script", "storyboard", "prompt", "analyze", "compare", "review"]),
    ("complex", ["architecture", "pipeline", "refactor", "debug", "spec", "plan"]),
]

def classify(task: str) -> str:
    for level, words in reversed(COMPLEXITY):
        if any(word in task.lower() for word in words):
            return level
    return "medium"

def health(timeout: float = 3.0) -> dict:
    try:
        # No proxies or redirects: this endpoint is only the local health check.
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args, **kwargs):
                return None
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        with opener.open(BASE + "/models", timeout=timeout) as response:
            raw = response.read(2_000_001)
        if len(raw) > 2_000_000:
            raise ValueError("catalog too large")
        data = json.loads(raw)
        rows = data.get("data")
        if not isinstance(rows, list):
            raise ValueError("invalid catalog")
        ids = [x.get("id") for x in rows if isinstance(x, dict) and isinstance(x.get("id"), str)]
        return {"available": True, "models": ids[:20], "scope": "catalog only; cost and inference not verified"}
    except Exception as exc:
        return {"available": False, "reason": type(exc).__name__, "hint": "existing FreeLLMAPI not reachable or catalog invalid"}

def _integer(value, low, high, name):
    if type(value) is not int or not low <= value <= high:
        raise ValueError("invalid " + name)
    return value

def _number(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError("invalid " + name)
    return float(value)

def plan(requirements: dict, candidates: list) -> dict:
    """Select advisory candidates only; evidence must be supplied by the caller.

    Supported task requirements: complexity 1..5, input_tokens, output_tokens,
    capabilities list (e.g. vision/tool_call/mcp), and optional quality_weights.
    A candidate needs explicit true capabilities and context/output limits,
    availability and quota. Scores are caller-supplied observations, not facts
    established by this function. Unknown billing never becomes zero.
    """
    if not isinstance(requirements, dict) or not isinstance(candidates, list) or len(candidates) > 100:
        raise ValueError("invalid plan inputs")
    complexity = _integer(requirements.get("complexity", 3), 1, 5, "complexity")
    input_tokens = _integer(requirements.get("input_tokens", 0), 0, 10_000_000, "input_tokens")
    output_tokens = _integer(requirements.get("output_tokens", 4096), 1, 131072, "output_tokens")
    capabilities = requirements.get("capabilities", [])
    if not isinstance(capabilities, list) or not all(isinstance(x, str) and 0 < len(x) <= 64 for x in capabilities):
        raise ValueError("invalid capabilities")
    weights = requirements.get("quality_weights", {"intelligence": 4, "coding": 3, "agent": 2, "reliability": 1})
    allowed_weights = {"intelligence", "coding", "agent", "reliability"}
    if not isinstance(weights, dict) or not weights or set(weights) - allowed_weights:
        raise ValueError("invalid quality_weights")
    for key, value in weights.items():
        _number(value / 10 if type(value) in (int, float) else value, key)
    if sum(weights.values()) <= 0:
        raise ValueError("invalid quality_weights")
    accepted, rejected = [], []
    seen = set()
    for candidate in candidates:
        if not isinstance(candidate, dict):
            raise ValueError("invalid candidate")
        name = candidate.get("id")
        if not isinstance(name, str) or not name or len(name) > 160 or name in seen:
            raise ValueError("invalid or duplicate candidate id")
        seen.add(name)
        reasons = []
        if "kimi" in name.lower():
            reasons.append("kimi_deferred_by_user")
        if candidate.get("available") is not True:
            reasons.append("availability_unknown_or_unavailable")
        if candidate.get("quota") != "available":
            reasons.append("quota_unknown_or_exhausted")
        if candidate.get("billing") not in ("verified_zero", "existing_subscription_manual"):
            reasons.append("billing_unknown_or_paid")
        caps = candidate.get("capabilities", {})
        if not isinstance(caps, dict) or any(caps.get(c) is not True for c in capabilities):
            reasons.append("required_capabilities_unverified")
        limits = candidate.get("limits", {})
        if not isinstance(limits, dict) or type(limits.get("context")) is not int or type(limits.get("output")) is not int or limits["context"] < input_tokens + output_tokens or limits["output"] < output_tokens:
            reasons.append("context_or_output_limit_unverified")
        scores = candidate.get("quality", {})
        try:
            if not isinstance(scores, dict) or not isinstance(candidate.get("evidence"), str) or not candidate["evidence"].strip():
                raise ValueError("missing evidence")
            total = sum(_number(scores.get(k), k) * w for k, w in weights.items()) / sum(weights.values())
        except (TypeError, ValueError):
            reasons.append("quality_evidence_incomplete")
            total = None
        if reasons:
            rejected.append({"id": name, "reasons": reasons})
        else:
            accepted.append({"id": name, "relative_score": round(total, 3), "evidence": candidate["evidence"], "billing": candidate["billing"]})
    accepted.sort(key=lambda x: (-x["relative_score"], x["id"]))
    return {"status": "ADVISORY_ONLY", "candidates": accepted, "rejected": rejected,
            "output_tokens": output_tokens, "timeout_seconds": min(600, 60 + complexity * 60 + output_tokens // 128),
            "max_attempts": min(3, len(accepted)), "cost_usd": None,
            "execution": "BLOCKED: no verified end-to-end zero-cost dispatcher", "automatic_fallback": False}

def route(task: str) -> dict:
    return {"task": task, "complexity": classify(task), "complexity_source": "legacy keyword heuristic; not used for selection",
            "server": health(), "verdict": "NOT VERIFIED", "reason": "structured task and verified dispatch policy required"}

def call(task: str, prompt: str, model: str = "", max_retries: int = 2) -> dict:
    # The previous implementation could route to paid/unknown models, auto-fallback,
    # log private prompts and claim cost=0. Never invoke an unproven billing path.
    return {"verdict": "BLOCKED", "reason": "no verified end-to-end zero-cost dispatcher", "cost_usd": None, "attempts": 0}

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cmd", choices=["health", "route", "call", "plan"])
    parser.add_argument("--task", default="")
    parser.add_argument("--prompt", default="")
    parser.add_argument("--model", default="")
    parser.add_argument("--plan-file", help="local JSON containing requirements and candidates; no secrets")
    args = parser.parse_args()
    try:
        if args.cmd == "health": result = health()
        elif args.cmd == "route": result = route(args.task)
        elif args.cmd == "call": result = call(args.task, args.prompt, args.model)
        else:
            if not args.plan_file: raise ValueError("plan-file required")
            p = Path(args.plan_file)
            if p.is_symlink() or not p.is_file() or p.stat().st_size > 1_000_000: raise ValueError("unsafe plan file")
            data = json.loads(p.read_text(encoding="utf-8"))
            result = plan(data["requirements"], data["candidates"])
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ValueError, TypeError, KeyError, OSError) as exc:
        print(json.dumps({"verdict": "BLOCKED", "reason": str(exc)}), file=sys.stderr)
        return 2

if __name__ == "__main__":
    sys.exit(main())
