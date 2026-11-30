# ChatGPT modules integration checkpoint — 2026-11-30

## Source and review

The user supplied a private Drive ZIP containing three prototypes. Its downloaded MD5 matched Drive metadata and the packaged file SHA-256 manifest matched; this checks consistency, not independent authorship or provenance. The archive contains no explicit standalone software license. The user requested integration; the archive and private creative drafts are not committed to Git. No credentials, live project state, or model calls were included in the tests.

The original package test suites ran with an isolated user/mount/network namespace and a temporary chroot, no credentials or network, read-only source and Python packages, and synthetic fixtures: handoff 14/14, video QC 12/12, editorial 12/12. FFmpeg was the existing imageio-ffmpeg v9.0.2 binary and FFprobe was `@ffprobe-installer/linux-x64@4.1.0`; this is not a test of live Codespace deployment or of a real artistic film. A namespace/chroot test is not a complete guarantee against malicious code or kernel vulnerabilities.

## Integration and boundaries

- Handoff: did not install the prototype's second database or replace existing shared memory. Added lease renewal and an optional atomic checkpoint-and-release operation to the existing local `scripts/studio/private_handoff.py`; both are opt-in, local primitives. Actor labels are not authenticated, data is plaintext, clocks can move, and lease expiry alone does not stop a process or fence external effects. Not a live multi-platform handoff.
- Editorial: integrated the reviewed structural checker through the existing factory `editorial-check` command and added guidance to the canonical script-director skill, not a second skill. No scene plan is produced and unsupported intent is not discarded. This is neither factual verification nor creative approval, and speech timing remains an estimate until actual synthesis.
- Final video QC: added an optional `final-qc` command for a hash-verified existing `scene_final`. It supplements rather than replaces frame-ledger QC. The subprocess uses a clean environment and network namespace and operates only on explicitly trusted local media; it does **not** confine filesystem access or sandbox untrusted videos. It writes a new private job report and contact sheet, fingerprints inputs/tools, checks the source again and refuses conflicting outputs. Both `PASS` and `REVIEW_REQUIRED` return zero; consumers must inspect `technical_status`. `FAIL` returns 2. None imply editorial approval or audibly verified quality.

## This checkpoint's tests

- New integration tests: editorial 1/1, final-QC stage 2/2, existing local handoff 6/6.
- Existing controller 7/7, Scene Director 8/8 and scene fork 2/2.
- Actual controller invocation of final QC on a temporary 2.5-second 180×320 synthetic clip: full decode succeeded, expected `FAIL` for resolution and duration, contact sheet created, source preserved, repeat returned `REUSED` with the same failing status. Not a production video audit.
- The private fictional film beat sheet has a structural pass without heuristic speech-budget warnings. Actual delivery timing, animation, narration, audio, creative review, and an iPhone link remain unverified. The story draft and assets are not public.

No paid APIs, Kimi or ElevenLabs credits were used. Three.js, HyperFrames and Remotion remain separately blocked; this work does not change their browser-security posture. Selective scene fork was not modified and its existing tests passed. OpenCode's speech and asset work was not replaced.
