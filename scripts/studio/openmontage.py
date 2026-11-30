#!/usr/bin/env python3
"""OpenMontage adapter — invokes the ORIGINAL upstream tree, never imitates it.

Upstream: https://github.com/OpenMontageInc/OpenMontage · AGPL-3.0 · pinned 2e003e65fa99a0f329478a2c1cdcf26bc481933a
License handling: the upstream tree stays separate (vendor/openmontage, gitignored, fetched by
vendor/fetch-openmontage.sh). No OpenMontage source is copied into studio files; this adapter only
runs upstream code by subprocess and reports what it actually returned.

Usage:
  openmontage.py status | doctor | preflight | pipelines | bridge | map
"""
import argparse, json, os, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PINNED = "2e003e65fa99a0f329478a2c1cdcf26bc481933a"
UPSTREAM = "https://github.com/OpenMontageInc/OpenMontage"
LICENSE = "AGPL-3.0"
CANDIDATES = [os.environ.get("OPENMONTAGE_ROOT", ""), str(ROOT / "vendor" / "openmontage"),
              str(Path.home() / "OpenMontage"), "./OpenMontage", "../OpenMontage",
              "/opt/OpenMontage", "/home/user/OpenMontage"]

PIPELINE_TO_STUDIO = {
    "cinematic": ("video_production", ["master-orchestrator", "script-director", "image-video-generation", "color-grading", "editing-sound"]),
    "clip-factory": ("video_production", ["master-orchestrator", "image-video-generation", "editing-sound"]),
    "documentary-montage": ("video_production", ["script-director", "editing-sound", "youtube-growth-engine"]),
    "animated-explainer": ("video_production", ["studio-2d", "script-director", "voice-lipsync"]),
    "animation": ("video_production", ["studio-2d", "studio-3d"]),
    "character-animation": ("video_production", ["studio-3d", "studio-2d"]),
    "avatar-spokesperson": ("voice", ["voice-lipsync", "script-director"]),
    "talking-head": ("voice", ["voice-lipsync", "editing-sound"]),
    "localization-dub": ("voice", ["voice-lipsync", "script-director"]),
    "podcast-repurpose": ("video_production", ["editing-sound", "youtube-growth-engine"]),
    "screen-demo": ("video_production", ["studio-2d", "editing-sound"]),
    "hybrid": ("video_production", ["master-orchestrator", "image-video-generation", "studio-2d"]),
    "framework-smoke": ("quality-gate", ["authenticity-check", "self-improvement"]),
}


def locate() -> Path | None:
    for c in CANDIDATES:
        if c and (Path(c) / "Makefile").exists() and (Path(c) / "pipeline_defs").exists():
            return Path(c).resolve()
    return None


def _git(root: Path, *a: str) -> str:
    try:
        return subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True,
                              timeout=20).stdout.strip()
    except Exception:
        return ""


def status() -> dict:
    root = locate()
    if not root:
        return {"verdict": "NOT INSTALLED", "license": LICENSE, "pinned_commit": PINNED, "upstream": UPSTREAM,
                "install": "bash vendor/fetch-openmontage.sh   # clones the pinned commit, never over an existing tree",
                "note": "no imitation is substituted: the adapter reports NOT INSTALLED until the original tree exists"}
    count = lambda rel: len(list((root / rel).glob("*"))) if (root / rel).exists() else 0
    return {"verdict": "PASS", "root": str(root), "license": (root / "LICENSE").read_text(errors="replace").splitlines()[0].strip()[:60]
            if (root / "LICENSE").exists() else "MISSING LICENSE FILE",
            "commit": _git(root, "rev-parse", "HEAD"), "pinned_commit": PINNED,
            "commit_matches_pin": _git(root, "rev-parse", "HEAD") == PINNED,
            "requires_python": (root / ".python-version").read_text().strip() if (root / ".python-version").exists() else "?",
            "requires_node": (root / ".node-version").read_text().strip() if (root / ".node-version").exists() else "?",
            "pipelines": count("pipeline_defs"),
            "agent_skill_files": len(list((root / ".agents").rglob("*.md"))) if (root / ".agents").exists() else 0,
            "tool_modules": len(list((root / "tools").rglob("*.py"))) if (root / "tools").exists() else 0,
            "upstream_tests": len(list((root / "tests").rglob("test_*.py"))) if (root / "tests").exists() else 0,
            "requirements": [l.split("#")[0].strip() for l in
                             (root / "requirements.txt").read_text().splitlines()
                             if l.split("#")[0].strip()] if (root / "requirements.txt").exists() else []}


def doctor() -> dict:
    """Runtime gaps that decide whether upstream features really work here (found empirically)."""
    root = locate()
    checks = {}
    checks["openmontage_tree"] = bool(root)
    checks["ffmpeg"] = bool(shutil.which("ffmpeg")) or bool(_imageio_ffmpeg())
    checks["ffprobe"] = bool(shutil.which("ffprobe"))
    checks["system_fonts"] = bool(shutil.which("fc-list")) or any(Path(p).exists() and any(Path(p).glob("*.ttf"))
                                                                 for p in ["/usr/share/fonts", "/usr/local/share/fonts"])
    for mod in ["yaml", "pydantic", "jsonschema", "dotenv", "PIL", "numpy", "requests",
                "fastapi", "uvicorn", "websockets", "openai"]:
        try:
            __import__(mod); checks[f"py:{mod}"] = True
        except Exception:
            checks[f"py:{mod}"] = False
    missing = [k for k, v in checks.items() if not v]
    impact = []
    if not checks["ffprobe"]:
        impact.append("ffprobe absent -> upstream local-audio validation and duration probes fail (5 contract tests depend on it); use a host with ffmpeg+ffprobe")
    if not checks["system_fonts"]:
        impact.append("no system fonts -> pygments image rendering (code snippets on screen) fails; install fonts-dejavu or similar")
    return {"verdict": "PASS" if not missing else "DEGRADED", "checks": checks, "missing": missing,
            "impact": impact or ["all checked runtime requirements satisfied"],
            "note": "reported honestly; nothing is claimed to work that was not run"}


def _imageio_ffmpeg() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return ""


def preflight(timeout: int = 180) -> dict:
    """Run upstream's OWN preflight (make preflight equivalent) — real discovery, zero paid calls."""
    root = locate()
    if not root:
        return {"verdict": "NOT VERIFIED", "reason": "OpenMontage tree not installed", **{k: v for k, v in status().items() if k in ("install", "pinned_commit")}}
    code = ("from tools.tool_registry import registry; import json; registry.discover();"
            "m=registry.provider_menu();"
            "print(json.dumps({'capabilities':len(m),'names':sorted(m),"
            "'available':sum(len(v.get('available',[])) for v in m.values()),"
            "'unavailable':sum(len(v.get('unavailable',[])) for v in m.values())}))")
    try:
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                           timeout=timeout, cwd=str(root))
    except subprocess.TimeoutExpired:
        return {"verdict": "FAIL", "reason": f"upstream preflight timed out after {timeout}s"}
    if r.returncode != 0:
        return {"verdict": "FAIL", "reason": "upstream preflight failed",
                "stderr_tail": (r.stderr or "")[-400:],
                "hint": "pip install -r vendor/openmontage/requirements.txt (free packages; no API keys needed for preflight)"}
    try:
        data = json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        return {"verdict": "FAIL", "reason": "unparsable preflight output", "stdout_tail": (r.stdout or "")[-300:]}
    return {"verdict": "PASS", "source": "upstream tools.tool_registry.provider_menu()", **data,
            "paid_calls": 0, "note": "availability is decided by env keys; no key was set and none is needed to discover"}


def pipelines() -> dict:
    root = locate()
    if not root:
        return {"verdict": "NOT VERIFIED", "reason": "OpenMontage tree not installed"}
    names = sorted(p.stem for p in (root / "pipeline_defs").glob("*.yaml"))
    return {"verdict": "PASS", "count": len(names), "pipelines": names}


def bridge() -> dict:
    """The concrete merge point with the Kimi HyperFrames layer (upstream ships the bridge)."""
    root = locate()
    if not root:
        return {"verdict": "NOT VERIFIED", "reason": "OpenMontage tree not installed"}
    f = root / "lib" / "hyperframes_style_bridge.py"
    mk = (root / "Makefile").read_text(errors="replace") if (root / "Makefile").exists() else ""
    return {"verdict": "PASS" if f.exists() else "MISSING",
            "bridge_file": str(f.relative_to(root)) if f.exists() else None,
            "make_targets": [t for t in ("hyperframes-doctor", "hyperframes-warm") if t + ":" in mk],
            "meaning": "playbook YAML -> CSS custom properties + DESIGN.md when render_runtime=hyperframes; "
                       "the playbook schema is NOT forked (upstream docstring), so Kimi HyperFrames styles stay authoritative",
            "kimi_hyperframes_status": "NOT VERIFIED from here (factory repo 403); run make hyperframes-doctor inside the factory"}


def map_to_studio() -> dict:
    p = pipelines()
    if p["verdict"] != "PASS":
        return {"verdict": "NOT VERIFIED", "reason": p.get("reason")}
    rows = []
    for name in p["pipelines"]:
        dom, skills = PIPELINE_TO_STUDIO.get(name, ("video_production", ["master-orchestrator"]))
        rows.append({"pipeline": name, "studio_domain": dom, "skills": skills})
    return {"verdict": "PASS", "mapped": len(rows), "unmapped": [r["pipeline"] for r in rows
                                                                 if r["pipeline"] not in PIPELINE_TO_STUDIO],
            "map": rows,
            "principle": "OpenMontage pipelines are invoked as production engines; studio skills stay the "
                         "quality/analysis/routing layer — no duplicated pipeline definitions"}


def main() -> int:
    ap = argparse.ArgumentParser(description="OpenMontage adapter (original upstream, AGPL-3.0)")
    ap.add_argument("cmd", choices=["status", "doctor", "preflight", "pipelines", "bridge", "map"])
    args = ap.parse_args()
    fn = {"status": status, "doctor": doctor, "preflight": preflight,
          "pipelines": pipelines, "bridge": bridge, "map": map_to_studio}[args.cmd]
    print(json.dumps(fn(), ensure_ascii=False, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
