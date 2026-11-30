# V9.7 continuation — targeted frame recovery (PARTIAL)

This continues V9.7; it does not advance the version. It adds `repair.py`, an adapter around the existing V9.2 renderer and V9.4 `production.py`, not a second renderer. The earlier V9.7 transfer instructions, limitations, evidence and checksums remain in `V97_HANDOFF.md` and `V97_SHA256SUMS`.

## What it does

Given a completed V9.4 job with `agent_plan`, speech, subtitles, shots, frame ledger and production record, the command detects missing or hash-mismatched frame files; maps them to scene numbers; creates a separate new job; copies required hash-verified inputs and frame ledger; repairs only the damaged frame numbers using the existing renderer's targeted repair; verifies all frames and re-encodes using the existing production adapter; generates its existing technical QC and records `recovery.json`. The source frame ledger, state, video and frame files are not modified. The original renderer fingerprint must still match: changed engine code, browser/dependency versions or scene settings block reuse. Successful execution is PARTIAL, not creative, editorial or factual approval.

Run in the existing working runtime:

```
python updates/v9_4_integration/repair.py --source SOURCE_JOB --target NEW_JOB --prefix GRAPHICS_PREFIX --ffprobe FFPROBE
python updates/v9_4_integration/factory.py status --job NEW_JOB
```

`NEW_JOB` must not exist or be inside the source. Default maximum is 20 bad frames; `--max-frames` explicitly allows at most 100. The new job consumes disk space for copied frames and a newly encoded video. A failed attempt leaves its new job for manual inspection; it does not overwrite or delete it. Stop all other writers before running: the controller lock cannot prevent direct invocation of the lower-level renderer. Browser OS sandbox and filesystem isolation remain unavailable; trusted local source and dependencies only. Source media/reference and HDR paths must still be available when needed. This is not cross-machine recovery certification. The recovery manifest does not contain media.

Automatic detection here is **only file/ledger integrity**, not detection or correction of bad composition, incorrect narration, visual semantics, transitions, subtitle quality or other creative problems. It repairs corrupted frames, not a changed scene plan; an existing render fingerprint blocks scene edits in the same job. The source video and audio are never published.

## Actual verification

A disposable copy of the previous ocean job was deliberately corrupted at frame 21; the source itself was not the original job. The new adapter found frame 21 in scene 1, rendered that frame in a separate job, reused all 54 verified frames during assembly, decoded a 54-frame MP4 with video/audio/subtitle, ran technical QC and passed V9.4 status integrity. The damaged frame, adjacent frame, source state and source MP4 hashes were unchanged after the run. Adjacent frame SHA on both sides: `8e03980e28cf4859dc0f4e9373c43a8e935037576871c15c6eeca138c860aa9f`. Damaged source frame SHA: `fb254e2d609e9dbb26f85bac143e7fadb96158b5da10dd5ddbc15ee35e606358`; repaired frame SHA: `1a8ce0874a760705b9cab254d15f6c90ad1b98e5b22453751397e63de95c6629`; derived MP4 SHA: `8b045a99f7c0abf5acaa50534cca55d6172b969c50f9eb0070c2250a41d37bc7`. This reuses the existing 180×320, 8 fps job and is a recovery test, not a new demonstration or 1080p validation. New temporary jobs are not committed. `v97_evidence/frame-recovery.json` is the saved recovery record.

Automated tests: V9.4 12/12, V9.2 4/4, V9.3 4/4. Tests include path traversal, symlink and existing-target refusals. Full concurrency, power failure, large-job and cross-machine tests remain open.

## Transfer for ChatGPT Codex

This continuation is relative to `f73209c0ff7b807b674e66e5a715b21178916c7e` and changes exactly four files:

- `updates/v9_4_integration/repair.py` (new)
- `updates/v9_4_integration/tests/test_repair.py` (new)
- `updates/v9_4_integration/v97_evidence/frame-recovery.json` (new)
- `updates/v9_4_integration/V97_RECOVERY_HANDOFF.md` (new)

`updates/v9_4_integration/V97_RECOVERY_SHA256SUMS` (new, fifth file) records the four checksums. Verify actual destination HEAD and original V9.7 dependencies; review and add files only if absent, do not overwrite; run tests and validate against the actual destination. The existing eight-file V9.5 manifest and previous V9.7 sums are unchanged. Do not transfer caches, media or credentials to Git.

## Remaining open work

Original HyperFrames/Remotion/OpenMontage are not integrated into this path. Safe GLTF/GLB loading, richer animation, transitions, motion blur, adjustable DOF and camera direction are not implemented. Reference integration still only maps approximate color, timing and camera labels. Graphify/Spec Kit/Code Mode integration, semantic QC and creative scene repair, original RTK, genuinely free FreeLLMAPI/OpenCode inference, true Arena↔Codex memory migration, complete clean-environment recovery, unified launcher, and an actual 1080×1920 30 fps V9.7 production test are not completed. The local V9.3 HD result predates this pipeline and is not a substitute. No paid API, Kimi, GPU, reinstallation or publication was used.
