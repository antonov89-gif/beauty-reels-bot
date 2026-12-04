#!/usr/bin/env python3
"""Read-only provenance and memory inventory. Private report; no rollout authorization."""
import importlib.util
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys
from contextlib import closing

spec = importlib.util.spec_from_file_location("rollout", Path(__file__).with_name("opencode-codespace-rollout.py"))
rollout = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = rollout
spec.loader.exec_module(rollout)
EXPECTED = {
    "/tmp/arena-deepseek-test-f4615iof", "/tmp/arena-exam-ukh7sevv",
    "/tmp/opencode/e2e-test", "/tmp/opencode/meta-capture",
    "/tmp/opencode/oc_tool_test", "/tmp/opencode/perm-test",
}
BACKUP_ID = "46965246909"
BACKUP_MANIFEST_SHA = "5fdb5608da1e98256c2add12286c30645d3b041c00587c272f4d9fd243fca385"

def open_db(path):
    return sqlite3.connect(path.resolve(strict=True).as_uri() + "?mode=ro", uri=True, timeout=5)

def private_file(path, value):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600), "w") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, default=str)
        stream.write("\n")

def private_dir(path):
    path.mkdir(mode=0o700, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("private report directory unsafe")
    return path

def main(run_id):
    if not re.fullmatch(r"[0-9]{1,20}", run_id):
        raise ValueError("invalid run id")
    server = rollout.Server.discover()
    server.health()
    contexts = rollout.inventory(server)
    home = Path(server.env["HOME"]).resolve(strict=True)
    missing = [(d,w) for d,w in contexts if not Path(d).is_dir()]
    result = {"run_id": run_id, "installation_authorized": False, "contexts": [],
              "memory_candidates": [], "inventory": [], "backup": {}}
    with closing(open_db(server.database())) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        result["session_count"] = db.execute("SELECT COUNT(*) FROM session").fetchone()[0]
        columns = {r[1] for r in db.execute("PRAGMA table_info(session)")}
        safe = [x for x in ("id","directory","title","time_created","time_updated","project_id","workspace_id") if x in columns]
        for directory, workspace in missing:
            record = {"directory":directory, "workspace":workspace, "sessions":[], "http":{}}
            for row in db.execute("SELECT "+",".join(safe)+" FROM session WHERE directory=?",(directory,)):
                item = dict(row)
                sid = item["id"]
                item["message_count"] = db.execute("SELECT COUNT(*) FROM message WHERE session_id=?",(sid,)).fetchone()[0]
                # Keep only evidence indicators; no message bodies, tool output, or credentials.
                flags = set()
                for (data,) in db.execute("SELECT data FROM part WHERE session_id=? AND json_extract(data,'$.type')='text' LIMIT 100",(sid,)):
                    try:
                        value = json.loads(data).get("text","")
                    except (ValueError, AttributeError):
                        continue
                    if not isinstance(value,str):
                        continue
                    value = value[:32768]
                    if directory in value:
                        flags.add("exact-directory-mentioned")
                    for marker in ("test","e2e","permission","diagnostic","deepseek","benchmark","meta-capture","oc_tool_test","arena-exam"):
                        if marker in value.casefold():
                            flags.add(marker)
                item["history_indicators"] = sorted(flags)
                record["sessions"].append(item)
            result["contexts"].append(record)
    for record, context in zip(result["contexts"], missing):
        for route, shape in (("/session/status",dict),("/pty",list)):
            try:
                code, body = server.get(route, rollout.query_for(context), accepted=(200,400,401,403,404,409,499,500,502,503,504))
                record["http"][route] = {"status":code, "shape_ok":isinstance(body,shape),
                    "active": sum(not isinstance(x,dict) or x.get("type") != "idle" for x in body.values()) if code==200 and isinstance(body,dict) else len(body) if code==200 and isinstance(body,list) else None}
            except Exception as exc:
                record["http"][route] = {"error":type(exc).__name__}
    backup = home / ".local/state/opencode-stability-backups" / BACKUP_ID
    try:
        manifest = backup / "manifest.json"
        if rollout.digest(manifest) != BACKUP_MANIFEST_SHA:
            raise ValueError("manifest mismatch")
        data = json.loads(manifest.read_text())
        copy = backup / "opencode.db"
        if rollout.digest(copy) != data["database_sha256"]:
            raise ValueError("database mismatch")
        with closing(open_db(copy)) as db:
            ids = {r[0] for r in db.execute("SELECT id FROM session")}
            result["backup"] = {"verified":True, "session_count":len(ids),
                "missing_paths_match":set(data["missing_contexts"])=={d for d,_ in missing},
                "archived_ids_present":all(s["id"] in ids for c in result["contexts"] for s in c["sessions"]),
                "source_paths":[entry["source"] for entry in data.get("file_sources",[]) if isinstance(entry,dict) and "source" in entry]}
    except Exception as exc:
        result["backup"] = {"verified":False,"error":type(exc).__name__}
    candidates = {server.base(k)/"memory" for k in ("DATA","CONFIG","STATE")}
    candidates.update({home/"youtube-factory/memory",home/"youtube-factory/state",Path("/workspaces/.arena-shared-memory/ACTIVE.json"),Path("/mnt/agents/output/youtube-content-factory")})
    for directory, _ in contexts:
        root = Path(directory)
        if root.is_dir():
            candidates.update(root/p for p in ("memory","state",".opencode/memory","AGENTS.md"))
    for path in sorted(candidates,key=str):
        if path.exists():
            result["memory_candidates"].append({"path":str(path),"type":"directory" if path.is_dir() else "file"})
    for context in contexts:
        if not Path(context[0]).is_dir():
            continue
        entry = {"directory":context[0]}
        for route in ("/agent","/skill","/mcp"):
            try:
                _, value = server.get(route,rollout.query_for(context))
                entry[route] = sorted(str(x.get("name","")) for x in value if isinstance(x,dict)) if isinstance(value,list) else sorted(value) if isinstance(value,dict) else None
            except Exception as exc:
                entry[route] = {"error":type(exc).__name__}
        result["inventory"].append(entry)
    root = private_dir(home/".local/state/opencode-archive-diagnostics")
    folder = root/run_id
    folder.mkdir(mode=0o700)
    private_file(folder/"report.json",result)
    print("Archive evidence collected; no installation approval generated.")
    print("Private report: ~/.local/state/opencode-archive-diagnostics/"+run_id+"/report.json")
    print("Sessions:",result["session_count"],"missing contexts:",len(missing),"archived sessions:",sum(len(c["sessions"]) for c in result["contexts"]))
    print("Expected paths match:",{d for d,_ in missing}==EXPECTED)
    print("Backup verified:",result["backup"].get("verified",False),"archived IDs preserved:",result["backup"].get("archived_ids_present",False))
    for n,c in enumerate(result["contexts"],1):
        print("Context",n,"session rows",len(c["sessions"]),"status",c["http"].get("/session/status",{}).get("status","unknown"),"pty",c["http"].get("/pty",{}).get("status","unknown"))
    print("Memory candidates:",len(result["memory_candidates"]),"live inventories:",len(result["inventory"]))

if __name__ == "__main__":
    os.umask(0o077)
    try:
        main(sys.argv[1])
    except Exception as exc:
        print("Archive diagnostic stopped safely:",type(exc).__name__)
        sys.exit(1)
