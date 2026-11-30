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


def ensure(target: Path, dry: bool = False) -> dict:
    text = target.read_text(encoding="utf-8") if target.exists() else ""
    miss = missing_rules(text)
    if not miss:
        return {"verdict": "PASS", "target": str(target), "changed": False,
                "rules_present": len(RULES), "note": "all studio ignore rules already present"}
    block = [MARK_BEGIN] + [f"{r}  # {why}" for r, why in miss] + [MARK_END]
    sep = "" if text.endswith("\n") or not text else "\n"
    new = text + sep + "\n".join(block) + "\n"
    if dry:
        return {"verdict": "PASS", "target": str(target), "changed": True, "dry_run": True,
                "would_add": [r for r, _ in miss]}
    if target.exists():
        import shutil, time
        shutil.copy2(target, target.with_suffix(f".bak-{int(time.time())}"))
    target.write_text(new, encoding="utf-8")
    return {"verdict": "PASS", "target": str(target), "changed": True, "added": [r for r, _ in miss],
            "existing_lines_preserved": len(text.splitlines()),
            "note": "append-only: no existing rule was removed or modified"}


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
