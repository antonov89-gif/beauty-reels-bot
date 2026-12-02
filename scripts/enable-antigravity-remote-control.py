#!/usr/bin/env python3
"""Enable the installed official Antigravity Remote Control daemon, if available."""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import hashlib
import os
import platform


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


def invoke_with_env(binary: str, extra: dict[str, str], *args: str) -> tuple[int, str]:
    environment = os.environ.copy()
    environment.update(extra)
    try:
        result = subprocess.run([binary, *args], capture_output=True, text=True,
                                timeout=45, check=False, env=environment)
        return result.returncode, result.stdout + "\n" + result.stderr
    except subprocess.TimeoutExpired:
        return 124, "timeout"
    except OSError:
        return 127, "unavailable"


def classify_error(output: str) -> str:
    value = output.casefold()
    if re.search(r"authentication required|not logged in|login required|not authenticated|sign in", value):
        return "google-auth-required"
    if re.search(r"remote control is not enabled|feature.*disabled|not available for (?:your )?account|not eligible", value):
        return "remote-control-disabled-or-ineligible"
    if re.search(r"failed to connect to bus|no medium found|dbus|systemd.*(?:not|unavailable)|user manager", value):
        return "headless-user-systemd-unavailable"
    if re.search(r"keyring|secret service|credential.*(?:read|load|store)|permission denied", value):
        return "credential-store-unavailable"
    if re.search(r"network|proxy|connect.*(?:timeout|refused)|tls|certificate", value):
        return "relay-network-error"
    if "timeout" in value:
        return "command-timeout"
    return "unknown-start-error"


def safe_version(binary: str) -> str:
    code, output = invoke(binary, "--version")
    first = next((line.strip() for line in output.splitlines() if line.strip()), "unknown")
    first = re.sub(r"[^A-Za-z0-9._+ -]", "", first)[:120] or "unknown"
    return f"exit={code}, value={first}"


def user_systemd_state() -> str:
    systemctl = shutil.which("systemctl")
    if not systemctl:
        return "absent"
    code, output = invoke(systemctl, "--user", "show-environment")
    if code == 0:
        return "available"
    return "unavailable-" + classify_error(output)


def main() -> int:
    agy = shutil.which("agy")
    if not agy:
        print("Antigravity Remote Control: blocked; official agy CLI absent.")
        return 1
    print(f"Antigravity CLI: {safe_version(agy)}; OS={platform.system().lower()}; stdin_tty={sys.stdin.isatty()}; user_systemd={user_systemd_state()}.")
    gemini_home = os.environ.get("GEMINI_HOME")
    config_candidates = [os.path.expanduser("~/.gemini"), gemini_home] if gemini_home else [os.path.expanduser("~/.gemini")]
    credential_markers = sum(1 for root in config_candidates if root and os.path.isdir(root) and any(
        os.path.exists(os.path.join(root, name)) for name in ("antigravity-cli", "oauth_creds.json", "credentials.json")))
    print(f"Google credential storage marker: {'present' if credential_markers else 'absent'}; contents not read.")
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
    start_error = classify_error(start_output) if start_code else "none"
    digest = hashlib.sha256(re.sub(r"https?://\S+|\b[A-Za-z0-9_-]{20,}\b", "<redacted>", start_output).encode()).hexdigest()
    print(f"Official daemon start command: exit={start_code}, reported_state={start_state}, error_class={start_error}, normalized_output_sha256={digest}; output suppressed.")
    if start_code and start_error in ("credential-store-unavailable", "google-auth-required") and credential_markers:
        # This only changes the child environment. It neither writes config nor exposes credentials.
        forced_code, forced_output = invoke_with_env(agy, {"GEMINI_FORCE_FILE_STORAGE": "true"}, "remote-control", "start")
        forced_state, _ = classify(forced_output)
        forced_error = classify_error(forced_output) if forced_code else "none"
        forced_digest = hashlib.sha256(re.sub(r"https?://\S+|\b[A-Za-z0-9_-]{20,}\b", "<redacted>", forced_output).encode()).hexdigest()
        print(f"File-storage retry: exit={forced_code}, reported_state={forced_state}, error_class={forced_error}, normalized_output_sha256={forced_digest}; environment-only, output suppressed.")
        if forced_code == 0:
            start_code, start_output = forced_code, forced_output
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
