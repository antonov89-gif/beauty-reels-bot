# Scene Director engine safety checkpoint — 2026-11-30

## Status

- Three.js V9.2: existing renderer, **not connected to Scene Director**; executable integration **BLOCKED**, not E2E verified. Its current declarative visuals are limited to four geometric primitives and are not an artistic Shorts pipeline.
- HyperFrames: Scene Director integration **BLOCKED**.
- Remotion: Scene Director integration **BLOCKED**; the previously identified insecure Chromium flag issue remains unresolved.
- Blender trusted GLB scenes and non-destructive selective fork: previous Codespace validation remains as documented in `scene-director-audio-revision-checkpoint-2026-11-30.md`; no new Codespace E2E run in this checkpoint.
- Animated FFmpeg/libass subtitles are opt-in and are not a Remotion integration. Full timeline, lip-sync, professional compositing and creative audiovisual review remain unverified.

## Review and rollback

A draft Three.js adapter and controller wiring were reviewed and removed before deployment. Checking npm package versions or hashes of package manifests alone does not authenticate executable package contents or transitive dependencies, and a runtime flag probe that imports a package outside the network namespace can itself execute code. Such checks are not a security boundary. The original renderer permits local file access and runs Chromium without its OS sandbox, so a network namespace alone does not prevent local file access or provide a general-purpose sandbox for untrusted code or assets. These issues must not be hidden by declaring the adapter integrated.

The sandbox used for this checkpoint did allow a local `unshare -Urn` and loopback setup; this does not contradict or supersede the earlier Codespace failure, and does not prove that this boundary is sufficient. No Codespace attempt was made in this checkpoint. The original V9.2 renderer and production `compile_shots` interfaces were inspected; `compile_shots` accepts only sphere, cube, torus and knot visuals. No rotating primitives were produced as a substitute for the requested film.

Regression tests now explicitly verify that Three.js, HyperFrames and Remotion plans are rejected by `scene-run` before any scene or sequence is created. Local results: Scene Director 8/8, scene fork 2/2, factory 7/7. These are unit/controller tests, not real engine E2E tests.

## Required next steps

1. Specify a trusted, reproducible runtime identity covering executable files and transitive dependencies, and isolate both browser and dependency inspection before connecting an adapter. Confirm filesystem, network and browser restrictions against the actual Codespace without modifying existing user services or credentials.
2. Check original HyperFrames and Remotion source, licenses, actual runtime interfaces and browser security flags; connect only when safe, and test with real original components. Do not bypass Chromium security to manufacture a pass.
3. Extend scene and timeline representation for real assets and compositing, preserve selective fork fingerprints and source outputs, and independently verify unchanged-scene reuse after each new engine integration.
4. Integrate outputs of OpenCode's audio work through existing contracts rather than duplicating its providers. Create and review an original 30–45 second 1080×1920/30 fps film, including listening and visual audit, and deliver privately only after it exists and is verified. Do not publish.
