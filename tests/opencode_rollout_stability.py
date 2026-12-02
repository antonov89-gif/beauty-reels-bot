"""Run the deployment controller against isolated stock and patched OpenCode executables."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
from unittest.mock import patch

from opencode_real_shell_stability import CREDS, THIS_FILE as MCP_FIXTURE, call, digest, stop, wait_for


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/opencode-codespace-rollout.py"


def exercise(stock, candidate):
    spec = importlib.util.spec_from_file_location("opencode_rollout", SCRIPT)
    rollout = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = rollout
    spec.loader.exec_module(rollout)
    with TemporaryDirectory(prefix="opencode-rollout-") as temp, socket.socket() as reserve:
        root = Path(temp)
        installed = Path(shutil.copy2(stock, root / "opencode"))
        project = root / "youtube-factory"
        secondary = root / "second-project"
        project.mkdir()
        secondary.mkdir()
        memory = project / ".opencode/memory"
        memory.mkdir(parents=True)
        (memory / "fact.md").write_text("local fixture")
        skill = project / ".opencode/skills/preserved"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("---\nname: preserved\ndescription: Fixture\n---\n\nFixture body.\n")
        (project / "opencode.json").write_text(json.dumps({
            "autoupdate": False,
            "mcp": {"fixture": {"type": "local", "command": [
                sys.executable, str(MCP_FIXTURE), "--mock-mcp", str(root / "mcp-marker")
            ], "timeout": 8000}},
        }))
        env = {
            "PATH": os.environ["PATH"], "HOME": temp, "OPENCODE_DB": str(root / "history.db"),
            "OPENCODE_SERVER_PASSWORD": CREDS["upstream"], "OPENCODE_DISABLE_AUTOUPDATE": "1",
            "OPENCODE_DISABLE_MODELS_FETCH": "1", "OPENCODE_DISABLE_DEFAULT_PLUGINS": "1",
            "OPENCODE_DISABLE_LSP_DOWNLOAD": "1", "OPENCODE_DISABLE_EXTERNAL_SKILLS": "1",
        }
        reserve.bind(("127.0.0.1", 0))
        rollout.PORT = reserve.getsockname()[1]
        reserve.close()
        with (root / "stock.log").open("w+") as log, patch.dict(os.environ, {"HOME": temp}):
            process = subprocess.Popen([installed, "serve", "--hostname", "127.0.0.1", "--port", str(rollout.PORT)],
                                       cwd=project, env=env, stdout=log, stderr=log, start_new_session=True)
            current = process
            request = {"mode": "apply", "sha256": digest(candidate), "memory_paths": []}
            operations = rollout.state_root()
            operations.mkdir(parents=True)
            try:
                wait_for(lambda: call(rollout.PORT, "/global/health", "upstream")[0] == 200)
                for directory in (project, secondary):
                    query = "?" + urlencode({"directory": str(directory)})
                    assert call(rollout.PORT, "/session" + query, "upstream", "POST", {"title": "fixture"})[0] == 200
                server = rollout.Server.discover()
                assert (str(secondary), None) in rollout.inventory(server)
                with patch.object(rollout.Server, "get", autospec=True) as probe:
                    probe.side_effect = lambda _, route, query: (
                        200, [{"id": "fixture-active"}] if route == "/pty" and query["directory"] == str(secondary)
                        else [] if route == "/pty" else {}
                    )
                    try:
                        rollout.require_idle(server, rollout.inventory(server))
                    except rollout.Gate as error:
                        assert "Active OpenCode" in str(error)
                    else:
                        raise AssertionError("Activity in the second project did not block rollout.")
                verify = rollout.verify_restart
                launched = []
                start = rollout.start

                def record_launch(*args):
                    result = start(*args)
                    launched.append(result)
                    return result

                def fail_postflight(*args, **kwargs):
                    verify(*args, **kwargs)
                    if kwargs["command_required"]:
                        raise rollout.Gate("Fixture mandatory post-install failure.")

                with patch.object(rollout, "start", side_effect=record_launch):
                    failed = operations / "1"
                    failed.mkdir()
                    with patch.object(rollout, "verify_restart", side_effect=fail_postflight):
                        result = rollout.maintain(failed, request, candidate)
                    assert result["status"] == "rolled-back", result
                    current = launched[-1]
                    assert digest(installed) == digest(stock)

                    applied = operations / "2"
                    applied.mkdir()
                    assert rollout.maintain(applied, request, candidate)["status"] == "passed"
                    current = launched[-1]
                    assert digest(installed) == digest(candidate)
                    for name in ("opencode.db", "private-files.tar", "backup-checksums.json", "binary/manifest.json"):
                        assert (applied / name).is_file()

                    rolled_back = operations / "3"
                    rolled_back.mkdir()
                    rollback = {**request, "mode": "rollback", "backup_run_id": "2"}
                    assert rollout.maintain(rolled_back, rollback, candidate)["status"] == "passed"
                    current = launched[-1]
                    assert digest(installed) == digest(stock)
                    print("REAL ROLLOUT: second-project activity gate, verified apply, automatic recovery, manual rollback passed.")
            except BaseException:
                log.seek(0)
                print(log.read()[-4000:], file=sys.stderr)
                raise
            finally:
                for item in set([current, process] + locals().get("launched", [])):
                    if item.poll() is None:
                        stop(item)


if __name__ == "__main__":
    exercise(*(Path(item).resolve(strict=True) for item in sys.argv[1:]))
