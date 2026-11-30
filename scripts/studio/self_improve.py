#!/usr/bin/env python3
"""Self-improvement loop scaffold: CREATE→RENDER→INSPECT→COMPARE→DIAGNOSE→IMPROVE→RETEST→LEARN.
Stdlib only. Reads a JSON report, validates defect fields, caps cycles at 3."""
import argparse, json, sys
from pathlib import Path

DEFECTS = ["lip_desync","face_drift","hand_deform","instability","anim_error","foot_slide",
           "lighting_error","color_error","camera_unnatural","weak_edit","long_pause",
           "weak_hook","subtitle_error","tech_defect"]
STAGES = ["CREATE","RENDER","INSPECT","COMPARE","DIAGNOSE","IMPROVE","RETEST","LEARN"]

def run(report: dict) -> dict:
    defects = report.get("defects", [])
    unknown = [d for d in defects if d not in DEFECTS]
    cycles = min(int(report.get("cycles", 1)), 3)
    return {"stages": STAGES, "defects": defects, "unknown_defects": unknown,
            "cycles": cycles, "within_budget": cycles <= 3,
            "verdict": "PASS" if not unknown and cycles <= 3 else "FAIL"}

def main() -> int:
    ap = argparse.ArgumentParser(description="Self-improvement loop")
    ap.add_argument("--report", required=True, help="JSON file with defects[] and cycles")
    args = ap.parse_args()
    r = run(json.loads(Path(args.report).read_text(encoding="utf-8")))
    print(json.dumps(r, ensure_ascii=False, indent=2))
    return 0 if r["verdict"] == "PASS" else 1

if __name__ == "__main__":
    sys.exit(main())
