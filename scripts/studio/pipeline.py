#!/usr/bin/env python3
"""23-step pipeline gate checker. Stdlib only."""
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STEPS = ["1_market","2_references","3_topic","4_history_check","5_script","6_retention",
         "7_storyboard","8_characters","9_voice","10_timing","11_visuals","12_generation",
         "13_clip_check","14_lipsync","15_color","16_edit","17_sound","18_subtitles",
         "19_independent_check","20_self_fix","21_export","22_youtube_pack","23_learn"]

def check(state: dict) -> dict:
    pipe = state.get("pipeline", {})
    done = [s for s in STEPS if pipe.get(s) == "done"]
    current = next((s for s in STEPS if pipe.get(s) != "done"), "COMPLETE")
    # gate rule: cannot be done if any earlier step not done
    violations = []
    seen_todo = False
    for s in STEPS:
        if pipe.get(s) == "done" and seen_todo:
            violations.append(s)
        if pipe.get(s) != "done":
            seen_todo = True
    return {"done": done, "current": current, "violations": violations,
            "ok": not violations}

def main() -> int:
    ap = argparse.ArgumentParser(description="Pipeline gate checker")
    ap.add_argument("--state", default="SESSION_STATE.json")
    args = ap.parse_args()
    state = json.loads((ROOT / args.state).read_text(encoding="utf-8"))
    r = check(state)
    print(json.dumps(r, ensure_ascii=False, indent=2))
    return 0 if r["ok"] else 1

if __name__ == "__main__":
    sys.exit(main())
