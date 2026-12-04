#!/usr/bin/env python3
"""Recover OmniRoute on loopback using the reviewed guardian already installed by the owner."""
import argparse
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import time

PORT = 20128


def listener_exists():
    result = subprocess.run(["ss", "-Hltn", f"sport = :{PORT}"], capture_output=True, text=True, timeout=5, check=True)
    return bool(result.stdout.strip())


def catalog():
    conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=2)
    try:
        conn.request("GET", "/v1/models")
        response = conn.getresponse()
        if response.status in (401, 403):
            return f"HTTP {response.status}; catalog requires existing credentials"
        if response.status == 200 and isinstance(json.loads(response.read(2 * 1024 * 1024)).get("data"), list):
            return "HTTP 200; model catalog available"
    except (OSError, ValueError, AttributeError, http.client.HTTPException):
        return None
    finally:
        conn.close()


def restore(guardian, expected):
    state = Path.home() / ".local/state/omniroute-start"
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(state / "guardian.lock", os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if listener_exists():
            health = catalog()
            if not health:
                raise ValueError("Port 20128 is occupied and the catalog is unverified.")
            return f"OmniRoute listener already present ({health})."
        info = guardian.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o022:
            raise ValueError("Expected the existing guardian to be an owner-controlled regular file.")
        if hashlib.sha256(guardian.read_bytes()).hexdigest() != expected:
            raise ValueError("Existing guardian SHA-256 does not match the reviewed script.")
        subprocess.run(["bash", "-n", guardian], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=5, check=True)
        subprocess.run(["bash", guardian], cwd=Path.home(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=45, check=True)
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            health = catalog()
            if health:
                return f"OmniRoute restored by the existing guardian ({health})."
            time.sleep(1)
        raise ValueError("Guardian returned, but the local model catalog did not become reachable.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("guardian_sha256")
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-f]{64}", args.guardian_sha256):
        parser.error("Expected the SHA-256 of the reviewed guardian.")
    os.umask(0o077)
    try:
        print(restore(Path.home() / ".local/bin/omniroute-guardian.sh", args.guardian_sha256))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"OmniRoute recovery stopped: {error}\n")


if __name__ == "__main__":
    main()
