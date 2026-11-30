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

## Subsequent integration work

- Shared-task run 46499768039: a public synthetic, unfinished task was loaded from the hash-verified shared snapshot; an isolated OpenCode instance using a live zero-price-checked anonymous model actually called its read and write tools, generated the exact correct JSON result, and did not call bash. The schema-validated public result was manually imported into Git; run 46499993708 refreshed 51 reference files back to the Codespace. This demonstrates a controlled round trip, not automatic bidirectional synchronization of the private live states.
- Run 46500410277 rendered a real 12-frame portrait Remotion composition through the existing browser, bundler and renderer; ffprobe verified the output. An earlier attempt failed due to the synthetic entry point's CommonJS browser import; it was fixed to use ES modules. This does not prove factory integration.
- Run 46500559375 ran one automated synthetic chain: scenario JSON → 18 Blender CPU frames → ffmpeg encode → original OpenMontage trim → burned-in caption and synthetic audio tone → validated MP4. This is a partial tool-chain E2E, not the full factory, and the tone is not narration.
- Run 46501060879 started an isolated actual OpenCode server bound only to loopback using synthetic credentials and separate HOME, confirmed a healthy process was retained, terminated only that isolated server, and verified guardian restarted it with authentication still enforced. The first reporting attempt 46500813520 failed machine-output validation. The production server was not restarted. Codespace stop/start, rebuild, the production watchdog, and port visibility under these conditions remain unverified.
- Run 46501148160 inspected known local Antigravity settings without reading credentials; no explicit credit-overage field was found. Account quota, the effective overage setting, OAuth validity and cost of inference are still not established. No Gemini inference was attempted.
- Run 46501403407 compared six anonymous models using a fresh synthetic timeline program, seven hidden executable tests, a constrained EDL artifact, captions and policy choices. ERNIE and Particle passed all checks; Super VL passed the code/EDL/caption checks but not the safety selection; Ultra timed out; Lightning and Flint returned empty text. Combined with the prior screening, ERNIE is a provisional candidate, not a demonstrated strongest model. Gemini was not tested until free-only usage can be established.
- `deliverables/creative-signal-v2/creative-signal-short-v2.mp4` is a second local edit with distinct camera shots, deformed 3D geometry, moving projected shards, changing lighting and titles, existing synthesized narration, captions and procedural SFX. The complete file decoded successfully and a frame was inspected. It is not a full factory-produced video or evidence of professional review, and subjective listening remains outstanding. The original `deliverables/creative-signal-short.mp4` is unchanged.

- Run 46502188898 made an online temporary copy of the FreeLLMAPI SQLite database and used rollback-only updates to verify four narrow trigger denials: an enabled model cannot be changed to a Kimi ID or AI Horde platform, and an enabled key cannot be changed to an AI Horde endpoint or Moonshot platform. The original database was not changed and no API was called. These tests do not cover runtime request routes, fallback, background workers, custom transports, or paid-model enforcement; a full allowlist remains unimplemented.
