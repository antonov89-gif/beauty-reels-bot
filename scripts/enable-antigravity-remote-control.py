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
from pathlib import Path
import stat


def native_environment():
    """Expose original executables through private symlinks, excluding only systemctl."""
    result = []
    root = Path.home() / '.local/state/antigravity-remote-control-path'
    for part in os.environ.get('PATH', '').split(os.pathsep):
        if not part:
            continue
        source = Path(part)
        if not (source / 'systemctl').exists():
            result.append(part)
            continue
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if root.is_symlink() or root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077:
            raise RuntimeError('Unsafe private executable view permissions')
        view = root / hashlib.sha256(str(source.resolve()).encode()).hexdigest()[:16]
        view.mkdir(mode=0o700, exist_ok=True)
        if view.is_symlink() or view.stat().st_uid != os.getuid() or view.stat().st_mode & 0o077:
            raise RuntimeError('Unsafe executable view directory')
        for entry in source.iterdir():
            if entry.name == 'systemctl' or not entry.is_file() or not os.access(entry, os.X_OK):
                continue
            target = view / entry.name
            if not os.path.lexists(target):
                target.symlink_to(entry.absolute())
            elif not target.is_symlink() or os.readlink(target) != str(entry.absolute()):
                raise RuntimeError('Unexpected executable view entry; refusing replacement')
        result.append(str(view))
    return {'PATH': os.pathsep.join(result)}


def daemon_shell_missing():
    matches = []
    for proc in Path('/proc').iterdir():
        if not proc.name.isdigit():
            continue
        try:
            if proc.stat().st_uid != os.getuid():
                continue
            args = (proc / 'cmdline').read_bytes().split(b'\0')
            if Path(os.fsdecode(args[0])).name != 'agy':
                continue
            env = dict(p.split(b'=', 1) for p in (proc / 'environ').read_bytes().split(b'\0') if b'=' in p)
            matches.append((args, os.fsdecode(env.get(b'PATH', b''))))
        except (OSError, ValueError):
            continue
    return len(matches) == 1 and b'remote-control' in matches[0][0] and not shutil.which('sh', path=matches[0][1])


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
    if re.search(r"failed to connect to (?:user )?bus|no medium found|system has not been booted with systemd|systemd is not running|systemd user (?:manager|service manager) (?:is )?(?:unavailable|not running)", value):
        return "headless-user-systemd-unavailable"
    if re.search(r"failed to (?:start|enable|register)|unit .*not found|job for .*failed|systemctl.*exit status", value):
        return "daemon-service-operation-failed"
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
    if code == 0 and not re.search(r"systemd is not running", output, re.I):
        return "available"
    return "unavailable-" + classify_error(output)


def systemd_diagnostics(start_output: str) -> None:
    """Emit fixed facts only; never publish command output or environment values."""
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    expected = Path("/run/user") / str(os.getuid())
    print(f"Runtime environment: XDG_RUNTIME_DIR_set={bool(runtime)}, "
          f"matches_uid_runtime={runtime == str(expected)}, "
          f"DBUS_SESSION_BUS_ADDRESS_set={bool(os.environ.get('DBUS_SESSION_BUS_ADDRESS'))}.")
    for label, path in (("uid-runtime", expected), ("selected-runtime", Path(runtime) if runtime else None)):
        try:
            info = path.stat() if path else None
            bus = (path / "bus").stat() if path else None
            print(f"DBus {label}: owner_matches={bool(info and info.st_uid == os.getuid())}, "
                  f"bus_socket={bool(bus and stat.S_ISSOCK(bus.st_mode))}.")
        except OSError:
            print(f"DBus {label}: runtime-or-bus-absent.")
    # Report exact known failure signatures rather than broad keyword guesses.
    signatures = {
        "dbus-connect-failed": r"failed to connect to (?:user )?bus",
        "systemd-not-pid1": r"system has not been booted with systemd",
        "unit-not-found": r"unit .{0,160} (?:not found|could not be found)",
        "enable-failed": r"failed to enable",
        "start-job-failed": r"job for .{0,160} failed|failed to start",
        "linger-failed": r"(?:linger|loginctl).{0,100}(?:failed|denied|not permitted)",
        "auth-required": r"authentication required|not logged in|no valid authentication",
        "keyring-error": r"(?:keyring|secret service).{0,100}(?:failed|unavailable|error)",
        "tty-unavailable": r"could not open.{0,20}tty|inappropriate ioctl",
        "permission-denied": r"permission denied|access denied",
    }
    def evidence(label, output):
        matches = [name for name, pattern in signatures.items() if re.search(pattern, output, re.I)]
        print(f"{label} failure signatures: {','.join(matches) or 'none-recognized'}; raw output suppressed.")
        # Only fixed dictionary words survive; identifiers, URLs, numbers, and tokens cannot pass.
        vocabulary = set('systemd systemctl dbus bus user manager service daemon remote control not is are was installed supported available running active inactive failed failure error start enable disabled enabled missing found no such file directory command cannot could connect connection permission denied access unavailable executable required boot booted session linux status successfully registered register unsupported shim stub container environment fatal exit'.split())
        words = re.findall(r"[A-Za-z0-9_@./:+?=-]+", output.casefold())
        safe = [word if word in vocabulary else '[omitted]' for word in words[:180]]
        print(f"{label} dictionary-only output: {' '.join(safe)}")
    evidence("CLI start", start_output)
    systemctl = shutil.which("systemctl")
    if systemctl:
        version_code, version_output = invoke(systemctl, "--version")
        version_match = re.search(r"^systemd\s+(\d+)\b", version_output, re.M)
        try:
            executable = Path(systemctl).resolve().read_bytes()
            script = executable.startswith(b'#!')
            digest = hashlib.sha256(executable).hexdigest()
        except OSError:
            script, digest = False, 'unreadable'
        print(f"systemctl executable: script={script}, sha256={digest}, version_exit={version_code}, systemd_version={version_match.group(1) if version_match else 'unrecognized'}.")
        evidence("systemctl version", version_output)
        for unit in ("antigravity-cli-daemon.service", "agy-remote-control.service"):
            code, output = invoke(systemctl, "--user", "show", unit, "--no-pager",
                                  "-p", "LoadState", "-p", "ActiveState", "-p", "SubState",
                                  "-p", "Result", "-p", "ExecMainCode", "-p", "ExecMainStatus", "-p", "NRestarts")
            fields = []
            for line in output.splitlines():
                if re.fullmatch(r"(?:LoadState|ActiveState|SubState|Result|ExecMainCode|ExecMainStatus|NRestarts)=[a-z0-9-]+", line):
                    fields.append(line)
            print(f"Service {unit}: query_exit={code}; " + ", ".join(fields))
            evidence("Service query", output)
            journal = shutil.which("journalctl")
            if journal:
                journal_code, logs = invoke(journal, "--user", "-u", unit, "-n", "40", "--since", "10 minutes ago", "--no-pager", "-o", "cat")
                print(f"Service journal {unit}: query_exit={journal_code}.")
                evidence("Service journal", logs)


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
    if daemon_shell_missing():
        environment = native_environment()
        stop_code, _ = invoke_with_env(agy, environment, 'remote-control', 'stop')
        print(f'Repair shell PATH on sole identified Remote Control daemon: official_stop_exit={stop_code}.')
        if stop_code:
            return 1
        start_code, start_output = invoke_with_env(agy, environment, 'remote-control', 'start')
        print(f'Official restart with original executable symlinks: exit={start_code}; no credentials changed.')
        verify_code, verify_output = invoke_with_env(agy, environment, 'remote-control', 'status')
        verify_state, verify_auth = classify(verify_output)
        print(f'Remote Control after PATH repair: exit={verify_code}, state={verify_state}, auth={verify_auth}.')
        return 0 if start_code == 0 and verify_code == 0 and verify_state == 'active' else 1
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
    if start_code:
        systemd_diagnostics(start_output)
    child_environment = {}
    systemctl = shutil.which("systemctl")
    if start_code and systemctl:
        probe_code, probe_output = invoke(systemctl, "--version")
        # Some devcontainers install a systemctl compatibility script that exits zero
        # while saying systemd is absent. Let agy's own no-systemd backend handle it.
        plain = ' '.join(re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]', '', probe_output).casefold().split())
        try:
            known_container_shim = hashlib.sha256(Path(systemctl).resolve().read_bytes()).hexdigest() == 'f064824354f8151bcb760542f1d908c10b27d4e020de2e9336889b6509bfde41'
        except OSError:
            known_container_shim = False
        shim = probe_code == 0 and (known_container_shim or "systemd is not running" in plain)
        if shim:
            child_environment = native_environment()
            fallback_code, fallback_output = invoke_with_env(agy, child_environment, "remote-control", "start")
            print(f"Official no-systemd fallback: exit={fallback_code}, "
                  f"error_class={classify_error(fallback_output) if fallback_code else 'none'}; "
                  "systemctl wrapper excluded only from child PATH; output suppressed.")
            if fallback_code:
                systemd_diagnostics(fallback_output)
    verify_code, verify_output = invoke_with_env(agy, child_environment, "remote-control", "status")
    verify_state, verify_auth = classify(verify_output)
    print(f"Antigravity Remote Control after: exit={verify_code}, state={verify_state}, auth={verify_auth}; output suppressed.")
    if verify_code == 0 and verify_state == "active":
        print("Antigravity Remote Control: active through the official CLI daemon.")
        return 0
    print("Antigravity Remote Control: not confirmed active; no auth, port, or Codespace keepalive settings changed.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
