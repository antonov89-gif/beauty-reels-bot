#!/usr/bin/env python3
"""Code Mode — the Cloudflare Code Mode pattern, implemented for this studio's own toolset.

Original pattern (upstream references in TOOL_INTEGRATION.json):
  @cloudflare/codemode 0.5.6 (MIT) · github.com/cloudflare/mcp (Apache-2.0)
  * expose ONE compact typed API instead of N tool schemas
  * two operations: search() to discover, execute() to run code that chains the calls
  * intermediate data stays inside the sandbox; only the focused result returns to the model
  * each result is capped (~6,000 tokens upstream); oversized JSON stays VALID — long lists keep
    their first items whole, long strings are clipped, every cut is marked '--- TRUNCATED ---'
  * sandbox: no network, 30s timeout; credentials never appear in results

This is a real executor (subprocess + filtering + measured savings), not a text skill and not a
substitute for skills: skills carry domain knowledge, Code Mode orchestrates tool calls.

Usage:
  code_mode.py search [--query text]           # compact typed API of studio tools
  code_mode.py execute --plan plan.json        # run a plan, truncate by token budget
  plan.json: [{"name":"probe","cmd":["python3","scripts/studio/media.py"],"max_tokens":1500}]
"""
import argparse, ast, json, re, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STUDIO = ROOT / "scripts" / "studio"
ALLOW = {"python3", "git", "ls", "cat", "grep", "wc", "head", "tail", "echo", "pwd", "sh", "bash"}
DENY_ARGS = re.compile(r"(--token|--password|--secret|--api-?key|-k\s)", re.I)
SECRET_RE = re.compile(r"(sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,}"
                       r"|xox[baprs]-[A-Za-z0-9-]{10,}|password\s*=\s*\S+)", re.I)
TRUNC_MARK = "--- TRUNCATED ---"
DEFAULT_TOKEN_BUDGET = 6000        # upstream caps each result at ~6,000 tokens
CHARS_PER_TOKEN = 4                # documented approximation

# Studio tools exposed as one compact typed API (probed live from --help, never hardcoded prose)
TOOL_SPECS = [
    ("media", "probe/frames/audio via FFmpeg"), ("subtitle_check", "SRT structure check"),
    ("lipsync_check", "Whisper word-timestamp offset"), ("color_check", "scopes/exposure/WB/drift"),
    ("self_improve", "defect -> FFmpeg fix -> re-check -> rollback"),
    ("reverse_video", "Simcraft breakdown of a reference video"),
    ("model_router", "FreeLLMAPI health/route/call"), ("memory_unified", "assets SHA-256 + memory scopes"),
    ("recover", "component recovery without reinstall"), ("spec_kit", "Spec Kit SDD workflow"),
    ("graph", "Graphify relation graph"), ("pipeline", "stage gates"), ("router", "skill routing"),
    ("discover", "skill/agent discovery"), ("autoactivate", "task -> skills"),
    ("skill_union", "merge skills by function"), ("openmontage", "OpenMontage adapter"),
    ("integration", "six-tool integration check"), ("system_check", "end-to-end joint run"),
]


def est_tokens(text: str) -> int:
    return max(1, len(text) // CHARS_PER_TOKEN)


def truncate_json(value, budget: int = DEFAULT_TOKEN_BUDGET):
    """Cap a result to a token budget while keeping it VALID JSON (upstream behaviour).

    Lists keep their first items whole, dicts keep their first keys whole, strings are clipped;
    every cut is marked with TRUNC_MARK. Returns (value, truncated)."""
    if budget <= 0:
        return TRUNC_MARK, True
    if isinstance(value, str):
        if est_tokens(value) <= budget:
            return value, False
        return value[: max(0, budget * CHARS_PER_TOKEN)] + f"\n{TRUNC_MARK}", True
    if isinstance(value, list):
        out, used, cut = [], 0, False
        for item in value:
            cost = est_tokens(json.dumps(item, ensure_ascii=False))
            if used + cost > budget:
                cut = True
                break
            out.append(item); used += cost
        if cut:
            if not out and value:
                first, _ = truncate_json(value[0], max(1, budget // 2))
                out.append(first)
            out.append(TRUNC_MARK)
        return out, cut
    if isinstance(value, dict):
        out, used, cut = {}, 0, False
        for k, v in value.items():
            cost = est_tokens(json.dumps({k: v}, ensure_ascii=False))
            if used + cost > budget:
                cut = True
                break
            out[k] = v; used += cost
        if cut:
            if not out and value:
                k0 = next(iter(value))
                v0, _ = truncate_json(value[k0], max(1, budget // 2))
                out[k0] = v0
            out[TRUNC_MARK] = f"remaining {max(0, len(value) - len(out) + 1)} keys dropped to stay in budget"
        return out, cut
    return value, False


def _doc_first_line(path: Path) -> str:
    """First meaningful docstring line — used when a tool has no argparse usage block."""
    try:
        doc = ast.get_docstring(ast.parse(path.read_text(encoding="utf-8", errors="replace"))) or ""
        for line in doc.splitlines():
            line = line.strip()
            if line and not line.lower().startswith(("usage", "original pattern", "@cloudflare")):
                return line[:160]
    except Exception:
        pass
    return ""


def search(query: str = "", budget: int = 1200) -> dict:
    """Compact typed API of the studio toolset: one line per tool, live usage from --help."""
    rows = []
    for name, purpose in TOOL_SPECS:
        p = STUDIO / f"{name}.py"
        if not p.exists():
            continue
        usage = ""
        try:
            r = subprocess.run([sys.executable, str(p), "--help"], capture_output=True,
                               text=True, timeout=15, cwd=str(ROOT))
            m = re.search(r"^usage:\s*(.+)$", (r.stdout or ""), re.M)
            usage = (m.group(1) if m else "").strip()[:160]
        except Exception:
            usage = ""
        if not usage:
            usage = _doc_first_line(p)
        if query and query.lower() not in f"{name} {purpose} {usage}".lower():
            continue
        rows.append({"tool": name, "purpose": purpose, "usage": usage})
    rows, _ = truncate_json(rows, budget)
    return {"api": rows, "operations": ["search(query)", "execute(plan)"],
            "tokens_est": est_tokens(json.dumps(rows, ensure_ascii=False)),
            "note": "one compact API instead of N tool schemas; intermediate data stays in the sandbox"}


def _guard(cmd: list[str]) -> str | None:
    if not cmd:
        return "empty command"
    prog = Path(cmd[0]).name if ("/" in cmd[0] or "\\" in cmd[0]) else cmd[0]
    if prog not in ALLOW:
        return f"command {cmd[0]!r} not in allowlist {sorted(ALLOW)}"
    if DENY_ARGS.search(" ".join(cmd)):
        return "credential-looking argument refused (secrets must never enter a plan)"
    return None


def run_step(step: dict) -> dict:
    """Execute one allowlisted step. Safety blocks are reported as BLOCKED, not FAIL."""
    cmd = step["cmd"]
    blocked = _guard(cmd)
    if blocked:
        return {"name": step.get("name", (cmd or ["?"])[0]), "verdict": "BLOCKED", "reason": blocked}
    budget = int(step.get("max_tokens", DEFAULT_TOKEN_BUDGET))
    t0 = time.time()
    try:
        r = subprocess.run(cmd, capture_output=True, text=True,
                           timeout=int(step.get("timeout", 30)), cwd=str(ROOT))
    except subprocess.TimeoutExpired:
        return {"name": step.get("name", " ".join(cmd)), "verdict": "FAIL", "reason": "timeout (30s default)"}
    raw = (r.stdout or "") + (r.stderr or "")
    scrubbed = SECRET_RE.sub("[REDACTED]", raw)
    limit = budget * CHARS_PER_TOKEN
    if step.get("json_output"):
        # oversized JSON stays VALID JSON: parsed, then structurally truncated (upstream behaviour)
        try:
            parsed = json.loads(scrubbed)
        except Exception:
            parsed = None
        if parsed is None:
            m = re.search(r"[\[{].*[\]}]", scrubbed, re.S)
            try:
                parsed = json.loads(m.group(0)) if m else None
            except Exception:
                parsed = None
        if parsed is not None:
            out, truncated = truncate_json(parsed, budget)
        else:
            out = scrubbed[:limit] + (f"\n{TRUNC_MARK}" if len(scrubbed) > limit else "")
            truncated = len(scrubbed) > limit
    else:
        out = scrubbed[:limit] + (f"\n{TRUNC_MARK}" if len(scrubbed) > limit else "")
        truncated = len(scrubbed) > limit
    kept = out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)
    return {"name": step.get("name", " ".join(cmd)),
            "verdict": "PASS" if r.returncode == 0 else "FAIL",
            "returncode": r.returncode, "raw_chars": len(raw), "kept_chars": len(kept),
            "raw_tokens_est": est_tokens(raw), "kept_tokens_est": est_tokens(kept),
            "saved_chars": len(raw) - len(kept), "truncated": truncated,
            "elapsed_s": round(time.time() - t0, 3), "output": out}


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
    raw_t = sum(s.get("raw_tokens_est", 0) for s in steps)
    kept_t = sum(s.get("kept_tokens_est", 0) for s in steps)
    return {"steps": steps, "raw_chars": raw, "kept_chars": kept, "saved_chars": raw - kept,
            "savings_pct": round((raw - kept) / raw * 100, 1) if raw else 0.0,
            "raw_tokens_est": raw_t, "kept_tokens_est": kept_t,
            "token_savings_pct": round((raw_t - kept_t) / raw_t * 100, 1) if raw_t else 0.0,
            "verdict": verdict_of(steps)}


def execute(plan) -> dict:
    return run_plan(plan if isinstance(plan, list) else plan.get("plan", []))


def main() -> int:
    ap = argparse.ArgumentParser(description="Code Mode executor (Cloudflare pattern)")
    sub = ap.add_subparsers(dest="op")
    s = sub.add_parser("search"); s.add_argument("--query", default=""); s.add_argument("--max-tokens", type=int, default=1200)
    e = sub.add_parser("execute"); e.add_argument("--plan", required=True)
    ap.add_argument("--plan", dest="plan_flat", default="")   # backwards compatible flat form
    args = ap.parse_args()
    if args.op == "search":
        print(json.dumps(search(args.query, args.max_tokens), ensure_ascii=False, indent=1))
    else:
        src = args.plan if args.op == "execute" else args.plan_flat
        if not src:
            ap.error("execute --plan plan.json is required")
        print(json.dumps(execute(json.loads(Path(src).read_text(encoding="utf-8"))), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
