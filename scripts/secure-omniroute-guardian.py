#!/usr/bin/env python3
"""Verify the saved OmniRoute guardian and remove group/other write access."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tarfile
from urllib.parse import urlsplit


def digest_bytes(data):
    return hashlib.sha256(data).hexdigest()


def read_regular(path, limit):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_size > limit:
            raise ValueError("Expected a small, owner-controlled regular file.")
        data = handle.read(limit + 1)
        if len(data) > limit:
            raise ValueError("File changed or exceeded its read limit.")
        return info, data


def audit(run_id):
    home = Path.home()
    backup = home / ".local/state/opencode-stability-backups" / run_id
    info, manifest_raw = read_regular(backup / "manifest.json", 2 * 1024 * 1024)
    if info.st_mode & 0o077:
        raise ValueError("Backup manifest permissions are not private.")
    manifest = json.loads(manifest_raw)
    if manifest.get("run_id") != run_id or manifest.get("format") != 1:
        raise ValueError("The specified backup manifest does not match this run.")
    archive = backup / "state-files.tar"
    archive_fd = os.open(archive, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(archive_fd, "rb") as handle:
        archive_info = os.fstat(handle.fileno())
        if not stat.S_ISREG(archive_info.st_mode) or archive_info.st_uid != os.getuid() or archive_info.st_mode & 0o077:
            raise ValueError("The backup archive is not an owner-controlled private regular file.")
        archive_sha = hashlib.file_digest(handle, "sha256").hexdigest()
    if archive_sha != manifest.get("file_archive_sha256"):
        raise ValueError("The backup archive is not private or its SHA-256 does not match.")

    target = home / ".local/bin/omniroute-guardian.sh"
    source = str(target)
    records = [item for item in manifest.get("file_sources", []) if item.get("source") == source]
    if len(records) != 1:
        raise ValueError("The backup does not contain exactly one copy of the installed guardian.")
    target_info, target_data = read_regular(target, 64 * 1024)
    if not stat.S_ISREG(target_info.st_mode):
        raise ValueError("The installed guardian is not a regular file.")
    with tarfile.open(archive, "r") as tar:
        member = tar.getmember(records[0]["archive"])
        if not member.isfile() or member.size != len(target_data):
            raise ValueError("The backed-up guardian entry has an unexpected type or size.")
        stream = tar.extractfile(member)
        if stream is None or stream.read(64 * 1024 + 1) != target_data:
            raise ValueError("The installed guardian differs from the pre-repair backup.")

    # The write removes only group/other write permission bits; execution and read access stay intact.
    new_mode = stat.S_IMODE(target_info.st_mode) & ~0o022
    if new_mode != stat.S_IMODE(target_info.st_mode):
        fd = os.open(target, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            current = os.fstat(fd)
            if (current.st_dev, current.st_ino, current.st_uid, current.st_mode) != (
                    target_info.st_dev, target_info.st_ino, target_info.st_uid, target_info.st_mode):
                raise ValueError("The guardian changed during the permission check.")
            os.fchmod(fd, new_mode)
            after = os.fstat(fd)
            if after.st_mode & 0o022 or os.read(fd, 64 * 1024 + 1) != target_data:
                raise ValueError("Permission hardening did not preserve the guardian file.")
        finally:
            os.close(fd)

    syntax = subprocess.run(["bash", "-n", str(target)], stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
    if syntax.returncode:
        raise ValueError("The guardian has invalid Bash syntax; it was not executed.")

    code = target_data.decode("utf-8")
    urls = set(re.findall(r"https?://[^\s\"'<>;|]+", code, re.I))
    destinations = set()
    for url in urls:
        parsed = urlsplit(url)
        if parsed.hostname and not re.fullmatch(r"(?:127(?:\.\d{1,3}){3}|localhost|::1)", parsed.hostname, re.I):
            destinations.add(parsed.hostname + (parsed.path or "/"))
    keywords = sorted(set(re.findall(r"\b(?:curl|wget|node|npm|pm2|docker|git|install|fetch|start|stop)\b", code, re.I)))
    fetch_templates = []
    endpoint_sources = {}
    for variable in ("HOST", "PORT"):
        assignments = re.findall(rf"(?m)^\s*(?:export\s+)?{variable}\s*=\s*([^;\n]+)", code)
        if not assignments:
            continue
        rhs = assignments[-1].strip().strip("'\"")
        refs = sorted(set(re.findall(r"\$\{?([A-Za-z_][A-Za-z0-9_]*)", rhs)))
        default = re.search(r":-([^}]+)", rhs)
        literal = default.group(1).strip("'\"") if default else rhs
        if variable == "HOST" and re.fullmatch(r"[A-Za-z0-9.-]+", literal):
            endpoint_sources[variable] = {"static_value": literal, "from_variables": refs}
        elif variable == "PORT" and literal.isdigit():
            endpoint_sources[variable] = {"static_value": literal, "from_variables": refs}
        else:
            endpoint_sources[variable] = {"from_variables": refs, "value": "dynamic or redacted"}
    for line in code.splitlines():
        if not re.search(r"\b(?:curl|wget)\b", line, re.I):
            continue
        value = line.split("#", 1)[0].strip()
        value = re.sub(r"(?i)(--header|-H)\s+(?:'[^']*'|\"[^\"]*\"|\S+)", r"\1 <header-redacted>", value)
        value = re.sub(r"(?i)(--data(?:-raw|-binary)?|-d|--user|-u)\s+(?:'[^']*'|\"[^\"]*\"|\S+)", r"\1 <value-redacted>", value)
        value = re.sub(r"https?://[^\s\"'<>;|]+", lambda match: match.group(0).split("?", 1)[0].split("#", 1)[0], value)
        fetch_templates.append(value[:300])
    mode = stat.S_IMODE(target.lstat().st_mode)
    print(json.dumps({
        "status": "guardian-secured",
        "backup_run_id": run_id,
        "guardian_mode": f"{mode:04o}",
        "guardian_sha256": digest_bytes(target_data),
        "bash_syntax": "valid; script was not executed",
        "static_command_terms": keywords,
        "external_fetch_destinations_without_query": sorted(destinations),
        "external_literal_url_count": len(destinations),
        "external_fetch_command_templates_redacted": fetch_templates,
        "endpoint_variable_sources": endpoint_sources,
    }, sort_keys=True))


if __name__ == "__main__":
    os.umask(0o077)
    try:
        if len(sys.argv) != 2 or not re.fullmatch(r"[0-9]{1,20}", sys.argv[1]):
            raise ValueError("A numeric verified backup run ID is required.")
        audit(sys.argv[1])
    except (OSError, ValueError, KeyError, TypeError, tarfile.TarError, subprocess.TimeoutExpired) as error:
        raise SystemExit(f"Guardian audit stopped safely: {error}")
