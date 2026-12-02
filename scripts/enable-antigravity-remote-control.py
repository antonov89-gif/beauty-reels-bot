#!/usr/bin/env python3
"""Enable the installed official Antigravity Remote Control daemon, if available."""
from __future__ import annotations

import re
import shutil
import subprocess
import sys


def classify(output: str) -> tuple[str, str]:
    value = output.casefold()
    negative = re.search(r"\b(?:not running|not registered|not connected|inactive|stopped|disabled)\b", value)
    if re.search(r"\b(?:not signed in|not authenticated|login required|sign in)\b", value):
        auth = "needs-sign-in"
    elif re.search(r"\b(?:signed in|authenticated)\b", value):
        auth = "authenticated"
    else:
        auth = "unknown"
    if negative:
        state = "inactive"
    elif re.search(r"\b(?:running|active|connected)\b", value):
        state = "active"
    elif re.search(r"\bregistered\b", value):
        state = "registered"
    else:
        state = "unknown"
    return state, auth


def invoke(binary: str, *args: str) -> tuple[int, str]:
    try:
        result = subprocess.run([binary, *args], capture_output=True, text=True,
                                timeout=45, check=False)
        return result.returncode, result.stdout + "\n" + result.stderr
    except subprocess.TimeoutExpired:
        return 124, "timeout"
    except OSError:
        return 127, "unavailable"


def main() -> int:
    agy = shutil.which("agy")
    if not agy:
        print("Antigravity Remote Control: blocked; official agy CLI absent.")
        return 1
    code, output = invoke(agy, "remote-control", "status")
    state, auth = classify(output)
    print(f"Antigravity Remote Control before: exit={code}, state={state}, auth={auth}; output suppressed.")
    if state == "active":
        print("Antigravity Remote Control: already active; no changes made.")
        return 0
    if code == 124 or code == 127:
        print("Antigravity Remote Control: blocked; status command timed out or could not start.")
        return 1

    start_code, start_output = invoke(agy, "remote-control", "start")
    # Never print CLI output: it may include account identifiers or local service details.
    start_state, _ = classify(start_output)
    print(f"Official daemon start command: exit={start_code}, reported_state={start_state}; output suppressed.")
    verify_code, verify_output = invoke(agy, "remote-control", "status")
    verify_state, verify_auth = classify(verify_output)
    print(f"Antigravity Remote Control after: exit={verify_code}, state={verify_state}, auth={verify_auth}; output suppressed.")
    if verify_code == 0 and verify_state == "active":
        print("Antigravity Remote Control: active through the official CLI daemon.")
        return 0
    print("Antigravity Remote Control: not confirmed active; no auth, port, or Codespace keepalive settings changed.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
