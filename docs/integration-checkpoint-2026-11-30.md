# Integration checkpoint — 2026-11-30

## Antigravity ACP

Run 46497944318 established a real ACP initialization and created an empty temporary session without a model prompt. ACP returned 10 available model entries, including `gemini-4-hydrogen-{high,xhigh,medium,low}` and `gemini-3.8-flash-{high,medium,low}`. A session and model list do not prove that a cached OAuth token is valid for inference, establish the account plan, or show remaining free quota. No interactive login, authorization change, API-key use, or model inference was performed. Official Individual plan terms and free quota must be verified for the account before inference; API billing is separate.

## Shared reference memory

Run 46496403897 refreshed the reference mirror from `d247416c856790b3688503a06049b0a7f85848a5` to `73d9012a8e0c446cc7c98da9387cf7d15dd44c80` with 47 manifest-verified files. `scripts/refresh-shared-snapshot.py` uses an exclusive lock, validates the current immutable snapshot, rejects stale expected revisions, stages the next snapshot and atomically replaces the pointer; six local unit tests cover conflict, modification, traversal, symlink, existing-target and idempotency cases. The two live state files are not replaced. Refresh is explicitly invoked, not automatic. OpenCode instructions point to the active snapshot, but their application in a new model session is not demonstrated. OpenCode-to-Arena synchronization and private-state conflict resolution are not implemented. Do not automatically publish private state to Git.

## FreeLLMAPI

The existing SQLite risk triggers remain narrow mitigations only. A complete fail-closed runtime allowlist covering all provider adapters, custom routes, transports, fallbacks, workers and catalog updates is not implemented or verified. Do not use FreeLLMAPI for inference until it is.

## Model comparison

Run 46496998251 used six explicit anonymous models after checking the live catalog reported zero prices, with synthetic inputs only. ERNIE, Ultra, Super VL, Particle and Flint each passed seven hidden merge-interval code tests, the timeline arithmetic, the specified risk selection and the five-item plan shape check. Lightning returned empty text. The plan was only checked for shape, not independent creative quality. Code was run in a restricted child with AST filtering and resource limits. The earlier run 46496185495 gave zeros because the initial harness rejected valid lambda/keyword syntax; those zero code results must not be treated as model failures. A later unit-tested harness produced the results above. This limited sample cannot establish the strongest model for factory management. ERNIE is a provisional candidate based on 10/10 on the earlier screening plus these results, not a proven winner; model availability, pricing and data policies can change.

## Tool tests

- Run 46497540878: isolated Blender CPU rendered eight changing portrait frames, ffmpeg muxed them with synthetic audio, and ffprobe confirmed dimensions, frame count and audio/video streams. This validates a small original-tool chain, not the factory pipeline.
- Run 46498217431: installed Graphify performed actual code-only extraction on a synthetic Python fixture, found both expected symbols, and produced a clustered report; no model call or private code.
- Run 46498428259: the original OpenMontage checkout's `VideoTrimmer` cut synthetic footage, reported success, and ffprobe measured the output within tolerance. This is not a complete OpenMontage workflow test.
- HyperFrames, Reverse Engineer Video, Code Mode, Spec Kit, all MCP servers, skills, agents and complete factory integration remain unverified.

## Video

`deliverables/creative-signal-short.mp4` is a local 15.2-second, 720×1280, 24 fps H.264/AAC motion study with selected synthetic English speech, CPU-rendered 3D sphere/orbits, moving camera projection, lighting, motion graphics, burned-in captions and procedural sound effects. It is AI-labelled; no music and no publication. `deliverables/shorts-captions.srt` provides separate captions. ffmpeg decoded the whole MP4 successfully; a frame was visually inspected. Caption boundaries were estimated using detected sentence pauses; full subjective listening, word-level alignment and professional creative review have not been performed. This renderer is an isolated test, not proof that the existing factory created the film, and is not a complex multi-scene production.

## Startup

The `ensure-running`/`start` workflow no longer invokes the destructive legacy `codespace-apply.sh` path. It preserves the configuration and runs the non-destructive guardian only when the existing port is registered private; the eight existing guardian tests passed. Run 46498020635 succeeded against the already healthy running service with the port private. This is not a crash, stopped-Codespace or rebuild recovery test. A missing registered port causes fail-closed refusal rather than unattended recovery; the watchdog and full restart path require further security and recovery testing.

Run 46498613787 subsequently refreshed the mirror to `a352fd8aabf1ac7b147dbf1987a109605a9f4bd5` with 49 verified files, including both checkpoint documents. `scripts/shared-memory-three-way.py` adds a locally tested private JSON merge-proposal primitive: independent dictionary edits can merge, arrays are atomic, conflicts produce no proposal and no inputs are overwritten. It is not wired to either live state or Git and is not bidirectional synchronization.
