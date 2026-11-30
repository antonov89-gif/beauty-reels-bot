#!/usr/bin/env python3
"""Unified memory read/write (JSON state + markdown append). Stdlib only."""
import argparse, json, sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / "SESSION_STATE.json"

def read_state() -> dict:
    return json.loads(STATE.read_text(encoding="utf-8"))

def write_state(state: dict) -> None:
    state["updated"] = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

def main() -> int:
    ap = argparse.ArgumentParser(description="Unified memory")
    ap.add_argument("cmd", choices=["read", "set-stage", "set-next"])
    ap.add_argument("value", nargs="?")
    args = ap.parse_args()
    s = read_state()
    if args.cmd == "read":
        print(json.dumps(s, ensure_ascii=False, indent=2))
    elif args.cmd == "set-stage":
        s["stage"] = args.value or s["stage"]; write_state(s); print(f"stage={s['stage']}")
    elif args.cmd == "set-next":
        s["next_action"] = args.value or s["next_action"]; write_state(s); print(f"next={s['next_action']}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
