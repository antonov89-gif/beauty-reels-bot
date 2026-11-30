#!/usr/bin/env python3
"""Session bootstrap: minimal context pack (AGENTS + state + graph status). Stdlib only."""
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

def main() -> int:
    state = json.loads((ROOT / "SESSION_STATE.json").read_text(encoding="utf-8"))
    graph_ok = (ROOT / "graph.json").exists()
    print("=== MASTER STUDIO V6.0 bootstrap ===")
    print(f"branch: {state.get('branch')} | king: {state.get('king_branch')} @ {state.get('king_commit','')[:8]}")
    print(f"stage: {state.get('stage')} | next: {state.get('next_action')}")
    print(f"graph.json: {'present' if graph_ok else 'MISSING — run: python3 scripts/studio/graph.py build'}")
    print("read next: AGENTS.md, GLOBAL_MEMORY.md, then router.py --task \"<task>\"")
    print("paid spend this session: 0 (no generation without owner yes)")
    return 0

if __name__ == "__main__":
    sys.exit(main())
