# Receiving agent instructions — V8 commit 08e67df + separately supplied audit

## Provenance and security
The `v8-08e67df/` directory is the tracked Git tree of commit 08e67df8535c8b3af21631f47395cff109e52039 from antonov89-gif/beauty-reels-bot. The `v8-supplement/` directory is a later, separate addition and is NOT part of that commit. Verify the outer ZIP SHA256 and internal `SHA256SUMS` before use. No credentials or provider calls are required. Do not commit backups, `.env`, vendor clones, outputs or media. Review AGPL-3.0 obligations before using OpenMontage. Never disable TLS checks.

## Safe application to the existing factory
1. Use the actual factory checkout and an appropriate dedicated branch. Ensure working tree clean; take and independently verify a full secure backup (including existing untracked persistent memory) outside the checkout. Verify restore before changing anything. Do not copy the entire snapshot over factory files.
2. Inspect `v8-08e67df/transfer/apply.sh` and `transfer/README.md`, note that this historical applier switches/creates a branch, invokes tests, writes registries, and its own backup can warn and continue; do not rely on its backup or assume idempotency on your factory. Review exclusion and registry merge behavior. Resolve all path conflicts manually before running.
3. In the factory copy ONLY the snapshot's `transfer/` as a reviewed new package if it does not already exist; if it exists, compare and merge without overwriting. Run `bash transfer/apply.sh <approved-working-branch>` and `bash transfer/verify.sh`. Inspect exit status, logs, `git status`, full diff, binary hashes, memory entries, skills, hooks and settings. A failure can leave partial changes; restore from your independently verified backup as needed. Inspect before staging: `git add -A` can capture secrets or videos. Never commit them.
4. Test repeat application on a disposable, representative clone of the real factory, compare file hashes and semantic registry/memory/hook content before and after the second run. No universal idempotency guarantee is made. Do not run an unreviewed bootstrap on production.
5. AFTER review, copy the two supplement Python files to the corresponding missing paths under the factory `scripts/studio/`, and copy the workflow to the corresponding missing path under `.github/workflows/`. Never overwrite existing files. Then run the audit and router below. Enable Actions only with owner approval; GitHub-hosted compute may have billing implications. The audit workflow runs on `push`, `pull_request` and manual dispatch, does not install dependencies, access secrets, start services, download models or make paid calls. It is a readiness audit, not a full functional or E2E test.

```sh
python3 scripts/studio/v8_portable_audit.py
python3 scripts/studio/v8_orchestrator.py --task 'analyze a reference video and plan a YouTube Short'
python3 scripts/studio/integration.py --json
python3 scripts/studio/freellmapi_ctl.py doctor
python3 scripts/studio/openmontage.py doctor
rtk gain
python3 scripts/studio/system_check.py --workdir /tmp/v8-check --brief
python3 -m unittest discover -s tests
bash transfer/verify.sh
```
These tools can write reports; review their side effects before running in a real checkout. Existing system_check's aggregate PASS can include NOT VERIFIED gaps; inspect each stage. Probe original tools and versions/licenses before installation. `rtk gain` checks the intended RTK identity. FreeLLMAPI requires a running service and its real database driver. Whisper CLI help is not inference: use an already-available local model and consented sample for a real inference test; never implicitly download weights. OpenMontage doctor/preflight is not proof of actual render. Follow `docs/TOOL_INTEGRATION_V8.md` for original pinned upstreams and recovery, only fetch missing dependencies after review. No reinstall of working tools.

## Session discovery
For each real Codex, Claude Code, Kimi and OpenCode environment, launch a fresh session in the factory, verify its documented project guidance/hook configuration is actually loaded, ask it to identify available tools and route a sample task, and record version, evidence and failures. Presence of a client or guidance file is NOT proof of session activation. Kimi support depends on actual environment; do not claim universal activation. Never expose secrets in logs.

## Status contract
Use independent evidence fields INSTALLED (files/package exist), FUNCTIONAL (real smoke operation succeeds), INTEGRATED (real interoperation succeeds), E2E VERIFIED (all required stages and quality gates passed on an actual MP4), BLOCKED (reason and remediation). No status is inferred from a preceding one. The supplement audit tests only presence and limited CLI identity/help, and intentionally does not assert integration or E2E.

## E2E acceptance plan (NOT RUN)
Use licensed reference video and supplied/local licensed visual and voice assets; explicitly label AI material where used. No paid calls without separate owner approval for each call. Save reproducible evidence, tool version and input/output hashes per stage (never secrets): reference analysis; script; shot-by-shot 30–60s storyboard; visuals; animation; narration; montage; timed subtitles; QC; MP4. Run original tools where supported; if any stage is missing or substituted without authorization, mark BLOCKED, not E2E VERIFIED. Validate duration with ffprobe (30–60s), playable video/audio, target aspect ratio, narration/subtitle timing, subtitle legibility and human review for authenticity, visual/voice continuity and output quality. Record per-stage status, final checksum, tool provenance and licensing. Do not publish without permission. The existing synthetic system check does not implement or prove this complete production test.
