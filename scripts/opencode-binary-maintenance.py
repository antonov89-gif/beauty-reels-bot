#!/usr/bin/env python3
"""Check, replace, or roll back an existing Linux OpenCode 1.19.6 executable."""
import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile

VERSION = "1.19.6"


def sha256(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def executable(path):
    path = path.resolve(strict=True)
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or not os.access(path, os.X_OK):
        raise ValueError("Expected an executable Linux ELF file.")
    with path.open("rb") as source:
        if source.read(4) != b"\x7fELF":
            raise ValueError("Expected an executable Linux ELF file.")
    return path


def check_version(path):
    with tempfile.TemporaryDirectory(prefix="opencode-version-") as home:
        env = {
            "PATH": os.defpath,
            "HOME": home,
            **{f"XDG_{name}_HOME": f"{home}/{name.lower()}" for name in ("CONFIG", "DATA", "STATE", "CACHE")},
            "OPENCODE_DISABLE_AUTOUPDATE": "1",
            "OPENCODE_DISABLE_MODELS_FETCH": "1",
        }
        result = subprocess.run([path, "--version"], cwd=home, env=env, capture_output=True, text=True, timeout=20)
    if result.returncode != 0 or result.stdout.strip() != VERSION:
        raise ValueError(f"{path.name}: expected --version to report exactly {VERSION}.")


def check_target(target):
    info = target.stat()
    if info.st_uid != os.getuid() or info.st_nlink != 1 or info.st_mode & 0o6022:
        raise ValueError("Installed executable must be user-owned, singly linked, and free of set-ID and group/world writes.")
    if "security.capability" in os.listxattr(target):
        raise ValueError("Installed executable has file capabilities. A package-specific procedure is required.")


def require_stopped(target):
    info = target.stat()
    for proc in Path("/proc").glob("[0-9]*"):
        link = proc / "exe"
        try:
            running = link.stat()
            if (running.st_dev, running.st_ino) == (info.st_dev, info.st_ino):
                raise ValueError(f"OpenCode executable is still in use (PID {proc.name}).")
            if os.readlink(link) == f"{target} (deleted)":
                raise ValueError(f"A previous copy of OpenCode is still running (PID {proc.name}).")
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue


@contextmanager
def maintenance_lock(target):
    lock = target.with_name(f".{target.name}.maintenance.lock")
    fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def inspect_candidate(target, candidate, expected):
    check_target(target)
    if not re.fullmatch(r"[0-9a-f]{64}", expected) or sha256(candidate) != expected:
        raise ValueError("Candidate SHA-256 does not match the reviewed artifact.")
    if sha256(target) == expected:
        raise ValueError("Installed executable already has the candidate SHA-256.")
    check_version(target)
    check_version(candidate)


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def replace(target, source, expected, current):
    fd, name = tempfile.mkstemp(prefix=f".{target.name}.", dir=target.parent)
    staged = Path(name)
    try:
        with os.fdopen(fd, "wb") as output, source.open("rb") as handle:
            shutil.copyfileobj(handle, output)
            output.flush()
            info = target.stat()
            if os.fstat(output.fileno()).st_gid != info.st_gid:
                os.fchown(output.fileno(), -1, info.st_gid)
            shutil.copystat(target, staged)
            attributes = {name: os.getxattr(target, name) for name in os.listxattr(target)}
            if attributes != {name: os.getxattr(staged, name) for name in os.listxattr(staged)}:
                raise ValueError("Staged executable does not preserve installed file attributes.")
            os.fsync(output.fileno())
        if sha256(staged) != expected:
            raise ValueError("Staged executable SHA-256 mismatch.")
        if sha256(target) != current:
            raise ValueError("Installed executable changed during maintenance.")
        require_stopped(target)
        os.replace(staged, target)
        sync_dir(target.parent)
    finally:
        staged.unlink(missing_ok=True)


def apply(target, candidate, candidate_sha256, backup):
    with maintenance_lock(target):
        inspect_candidate(target, candidate, candidate_sha256)
        require_stopped(target)
        original = sha256(target)
        backup.mkdir(mode=0o700)  # must be new and outside the checkout
        copy = backup / "opencode.original"
        with target.open("rb") as source, copy.open("xb") as output:
            shutil.copyfileobj(source, output)
            output.flush()
            os.fsync(output.fileno())
        if sha256(copy) != original:
            raise ValueError("Backup SHA-256 does not match the existing executable.")
        with (backup / "manifest.json").open("x") as output:
            json.dump({"installed": str(target), "version": VERSION, "original_sha256": original,
                       "candidate_sha256": candidate_sha256}, output)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
        sync_dir(backup)
        sync_dir(backup.parent)
        replace(target, candidate, candidate_sha256, original)


def rollback(target, backup):
    if backup.is_symlink() or backup.stat().st_uid != os.getuid() or backup.stat().st_mode & 0o077:
        raise ValueError("Rollback requires the original private backup directory.")
    manifest = json.loads((backup / "manifest.json").read_text())
    if (manifest["installed"], manifest["version"]) != (str(target), VERSION):
        raise ValueError("Backup does not correspond to this OpenCode executable.")
    copy = backup / "opencode.original"
    with maintenance_lock(target):
        check_target(target)
        if sha256(copy) != manifest["original_sha256"]:
            raise ValueError("Backup executable failed SHA-256 verification.")
        if sha256(target) != manifest["candidate_sha256"]:
            raise ValueError("Installed executable has changed since this backup was created.")
        replace(target, copy, manifest["original_sha256"], manifest["candidate_sha256"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("check", "apply", "rollback"):
        command = commands.add_parser(action)
        command.add_argument("--installed", type=Path, required=True)
        if action != "rollback":
            command.add_argument("--candidate", type=Path, required=True)
            command.add_argument("--candidate-sha256", required=True)
        if action != "check":
            command.add_argument("--backup-dir", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        target = executable(args.installed)
        if args.action == "rollback":
            rollback(target, args.backup_dir.absolute())
        else:
            candidate = executable(args.candidate)
            if args.action == "check":
                inspect_candidate(target, candidate, args.candidate_sha256)
            else:
                apply(target, candidate, args.candidate_sha256, args.backup_dir.absolute())
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        parser.exit(1, f"OpenCode {args.action} stopped: {error}\n")
    print(f"OpenCode {VERSION}: {args.action} passed.")


if __name__ == "__main__":
    main()
