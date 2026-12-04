#!/usr/bin/env python3
"""Stop ONLY the OpenCode browser/mobile gateway process. Never touches OpenCode.

Round 7: no substring matching on the command line any more. A process is considered
to be our gateway only when ALL of the following hold:

  * the process belongs to the current uid (`/proc/PID` owner);
  * its executable (`/proc/PID/exe`, resolved) is a Node.js binary with that exact name;
  * argv[0] is that same executable (absolute) or a bare node name;
  * one of the arguments is an ABSOLUTE path whose basename is exactly
    `opencode-browser-gateway.js` (not a suffix, not a substring), it exists, is a
    regular file and is owned by us;
  * that path lies under an allowed root (default: $HOME; override with --allow-root).

This keeps `sleep 600 opencode-browser-gateway.js`, a decoy in /tmp, or a wrapper script
that merely mentions the name from being signalled.

Usage (inside the Codespace):
  python3 kill-gateway.py [--dry-run] [--grace 5] [--pid PID] [--allow-root DIR]...
Exit codes: 0 = nothing left running, 1 = something survived, 2 = bad usage.
"""
import argparse, os, pathlib, signal, sys, time

NAME = "opencode-browser-gateway.js"
NODE_NAMES = {"node", "nodejs", "node.exe"}


def proc_args(pid: int):
    base = pathlib.Path("/proc") / str(pid)
    return [a.decode("utf-8", "replace") for a in (base / "cmdline").read_bytes().split(b"\0") if a]


def gateway_args(pid: int, uid: int, allowed_roots):
    """Return a short description of the argv if PID is really our gateway, else None."""
    base = pathlib.Path("/proc") / str(pid)
    try:
        if base.stat().st_uid != uid:                      # owner must match
            return None
        exe = os.path.realpath(os.readlink(base / "exe"))   # exact executable
        if os.path.basename(exe) not in NODE_NAMES:
            return None
        args = proc_args(pid)
    except OSError:
        return None
    if not args:
        return None
    argv0 = args[0]
    if os.path.isabs(argv0):
        if os.path.realpath(argv0) != exe:
            return None
    elif os.path.basename(argv0) not in NODE_NAMES:
        return None

    script = None
    for arg in args[1:]:
        if not arg.startswith("/"):
            continue
        if os.path.basename(arg) != NAME:                   # exact basename
            continue
        script = os.path.realpath(arg)
        break
    if script is None or not os.path.isfile(script):
        return None
    try:
        if pathlib.Path(script).stat().st_uid != uid:       # script owner must match
            return None
    except OSError:
        return None
    if allowed_roots:
        script_ok = any(script == r or script.startswith(r.rstrip("/") + "/") for r in allowed_roots)
        if not script_ok:
            return None
    return args[:4]


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--grace", type=float, default=5.0)
    ap.add_argument("--pid", type=int, default=None, help="only this process id")
    ap.add_argument("--allow-root", action="append", default=None,
                    help="only scripts under this directory may be killed (default: $HOME)")
    args = ap.parse_args()

    me, uid = os.getpid(), os.getuid()
    home = os.path.realpath(os.environ.get("HOME") or str(pathlib.Path.home()))
    roots = [os.path.realpath(r) for r in (args.allow_root or [home])]
    if not args.allow_root and len(roots) == 0:
        roots = [home]

    targets = []
    if args.pid is not None:
        if args.pid in (me, os.getppid()):
            print("refusing to target my own process")
            return 2
        desc = gateway_args(args.pid, uid, roots)
        if desc:
            targets.append((args.pid, desc))
        else:
            print(f"pid {args.pid} is not our gateway (exe/path/owner mismatch)")
            return 0
    else:
        for p in pathlib.Path("/proc").iterdir():
            if not p.name.isdigit():
                continue
            pid = int(p.name)
            if pid in (me, os.getppid()):
                continue
            desc = gateway_args(pid, uid, roots)
            if desc:
                targets.append((pid, desc))

    if not targets:
        print("no gateway process found")
        return 0
    for pid, desc in targets:
        print(f"{'would kill' if args.dry_run else 'stopping'} pid {pid}: {' '.join(desc)}")
        if args.dry_run:
            continue
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass

    if args.dry_run:
        return 0

    deadline = time.time() + args.grace
    while time.time() < deadline:
        if not any(alive(pid) for pid, _ in targets):
            print("stopped cleanly")
            return 0
        time.sleep(0.2)

    for pid, _ in targets:
        if alive(pid):
            print(f"SIGKILL pid {pid}")
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass
    time.sleep(0.3)
    if any(alive(pid) for pid, _ in targets):
        print("ERROR: gateway survived SIGKILL")
        return 1
    print("stopped (after SIGKILL)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
