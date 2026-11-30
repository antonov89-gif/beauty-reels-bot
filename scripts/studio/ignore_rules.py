#!/usr/bin/env python3
"""Idempotent .gitignore guard for the unified studio.

Why: the transfer adds a 163 MB AGPL-3.0 upstream tree (vendor/openmontage), a backup directory and
generated reports. On a foreign base (the Kimi factory) our ignore rules may be absent, so a routine
`git add -A` could commit the upstream tree, backups or media. This tool APPENDS only the rules that
are missing — it never removes or rewrites an existing line, and it never touches auth files.

Usage: ignore_rules.py [--target .gitignore] [--dry-run] [--check]
"""
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MARK_BEGIN = "# --- studio transfer ignore block (managed by scripts/studio/ignore_rules.py) ---"
MARK_END = "# --- end studio transfer ignore block ---"
RULES = [
    (".env", "secrets: never committed"),
    ("*.pem", "secrets"),
    ("*.key", "secrets"),
    ("vendor/openmontage/", "AGPL-3.0 upstream tree (163 MB) fetched by vendor/fetch-openmontage.sh"),
    ("vendor/*/", "any vendored upstream clone stays out of git unless explicitly tracked"),
    (".arena-backup/", "pre-apply tar backups"),
    ("__pycache__/", "python cache"),
    ("*.pyc", "python cache"),
    ("node_modules/", "npm deps"),
    ("*.mp4", "renders and source video are not committed (king media lives on the king branch)"),
    ("*.mov", "renders"),
    ("*.wav", "audio renders"),
    ("*.mp3", "audio renders"),
    ("model_usage.jsonl", "runtime token/cost log"),
    ("*.bak-*", "timestamped backups written by the merge/ignore tools before they change a file"),
    ("SYSTEM_CHECK_WORKDIR/", "joint system check scratch renders"),
]


def _rule_token(line: str) -> str:
    """The pattern part of a .gitignore line, with any trailing comment stripped."""
    line = line.strip()
    if not line or line.startswith("#"):
        return ""
    return line.split()[0]


def missing_rules(text: str) -> list[tuple[str, str]]:
    present = {_rule_token(l) for l in text.splitlines()}
    return [(r, why) for r, why in RULES if r not in present]


def _split_managed(text: str):
    """Return (head, tail, managed_rules) when a managed block exists, else (text, "", None)."""
    if MARK_BEGIN in text and MARK_END in text:
        head, rest = text.split(MARK_BEGIN, 1)
        block, tail = rest.split(MARK_END, 1)
        rules = [l.strip() for l in block.splitlines() if l.strip() and not l.strip().startswith("#")]
        return head, tail.lstrip("\n"), rules
    return text, "", None


def _render_block(rules: list[str]) -> str:
    """gitignore has NO inline comments: a '#' only starts a comment at the beginning of a line,
    so every explanation goes on its own line above the pattern (writing 'x/  # why' produces an
    inert pattern that matches nothing — the V8.2 bug this replaces)."""
    why = dict(RULES)
    lines = [MARK_BEGIN]
    for r in rules:
        if r in why:
            lines.append(f"# {why[r]}")
        lines.append(r)
    lines.append(MARK_END)
    return "\n".join(lines) + "\n"


def ensure(target: Path, dry: bool = False) -> dict:
    """Append (or refresh) ONE managed block with the missing rules. Foreign lines are never touched."""
    text = target.read_text(encoding="utf-8") if target.exists() else ""
    head, tail, managed = _split_managed(text)
    foreign_present = {_rule_token(l) for l in head.splitlines()} | {_rule_token(l) for l in tail.splitlines()}
    wanted = [r for r, _ in RULES if r not in foreign_present]
    new_block = _render_block(wanted)
    before = _render_block(managed) if managed is not None else None
    new_text = head.rstrip("\n") + ("\n\n" if head.strip() else "") + new_block + (("\n" + tail) if tail else "")
    if new_text == text:
        return {"verdict": "PASS", "target": str(target), "changed": False,
                "rules_present": len(RULES), "note": "managed block already correct"}
    if dry:
        return {"verdict": "PASS", "target": str(target), "changed": True, "dry_run": True,
                "would_manage": wanted, "replaces_existing_block": before is not None}
    if target.exists():
        import shutil, time
        shutil.copy2(target, str(target) + f".bak-{int(time.time())}")
    target.write_text(new_text, encoding="utf-8")
    return {"verdict": "PASS", "target": str(target), "changed": True, "managed_rules": wanted,
            "refreshed_existing_block": before is not None,
            "foreign_lines_preserved": len([l for l in (head + tail).splitlines() if l.strip()]),
            "note": "append/refresh of ONE managed block; no foreign rule removed or modified"}


def check(target: Path) -> dict:
    text = target.read_text(encoding="utf-8") if target.exists() else ""
    miss = missing_rules(text)
    return {"verdict": "PASS" if not miss else "FAIL", "target": str(target),
            "missing": [r for r, _ in miss]}


def main() -> int:
    ap = argparse.ArgumentParser(description="Idempotent .gitignore guard")
    ap.add_argument("--target", default=str(ROOT / ".gitignore"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    t = Path(args.target)
    print(json.dumps(check(t) if args.check else ensure(t, args.dry_run), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
