#!/usr/bin/env python3
"""Apply reviewed edits only to a clean, exact upstream checkout."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

PIN = "f4e363c8295fa90a03dddc451882fffe8fbce357"
HERE = Path(__file__).resolve().parent

def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()

def blob(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()

def apply(root):
    root = root.resolve(strict=True)
    if git(root, "rev-parse", "HEAD") != PIN or git(root, "status", "--porcelain"):
        raise SystemExit("Need a clean checkout at the exact upstream commit")
    original = root / "packages/app/src/context/server-sdk.tsx"
    target = root / "packages/app/src/context/event-stream-recovery.ts"
    sdk = root / "packages/sdk/js/src/v2/gen/core/serverSentEvents.gen.ts"
    if blob(original.read_bytes()) != "7dd2a6e59edff7f70e521eee2055db3ce5f3b9b4":
        raise SystemExit("Unexpected original app blob")
    if blob(sdk.read_bytes()) != "056a812593223d1fed57b7b0bbaac58f4ab37c23":
        raise SystemExit("Unexpected original SDK blob")
    helper = (HERE / "event-stream-recovery.ts").read_bytes()
    if blob(helper) != "a9632ba3547c21cfcb0f443e49e7f1e773081043" or target.exists() or target.is_symlink():
        raise SystemExit("Unexpected helper or existing target")
    text = original.read_bytes().decode("utf-8")
    for old, new in json.loads((HERE / "edits.json").read_text()):
        if text.count(old) != 1:
            raise SystemExit("Ambiguous or missing edit anchor")
        text = text.replace(old, new, 1)
    with target.open("xb") as f:
        f.write(helper)
    original.write_bytes(text.encode("utf-8"))
    print("Pinned source verified and reviewed anchors applied")

if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: apply-review.py /path/to/disposable/upstream")
    apply(Path(sys.argv[1]))
