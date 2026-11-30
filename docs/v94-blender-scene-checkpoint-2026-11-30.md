# V9.4 Blender character scene checkpoint

User model-role preferences are recorded in `docs/model-roles-provisional-2026-11-30.md`; these are not confirmed model availability or official integrations. Kimi was not called.

## Implemented

The existing V9.4 `factory.py` has an additive `blender-scene` stage; the prior V9.2 Three.js render path is unchanged. The new stage executes the installed original Blender in CPU mode with factory startup, auto-execution disabled, a sanitized environment and a trusted, versioned procedural script. The script builds a stylized multi-part character, floor, separate eyes, arms, feet, moving small objects, three area lights and an animated camera; it renders actual PNG frames. FFmpeg encodes a silent H.264 scene, ffprobe checks dimensions and frame count and FFmpeg fully decodes it. V9.4 job state records the artifact hash and a fingerprint incorporating the stage, scene, Blender, FFmpeg and ffprobe executable hashes and render parameters. An existing matching render can be reused; changed fingerprints or untracked directories are rejected. Failed outputs are preserved for inspection, not silently overwritten.

This is one fixed procedural scene and a real controller-invoked local tool, not an autonomous scene planner, full production sequence, imported character, rigging, lip-sync, asset interchange, audio or professional quality certification. The Blender process is not a general-purpose sandbox; no third-party .blend, scripts or untrusted assets may be passed to this stage. `--disable-autoexec` and environment cleaning are not network isolation or a security boundary. The stage is callable from the controller but is not yet integrated into the existing `production.py` assembly or motion-graphics stack.

## Real bounded test

GitHub Actions `46512721437` used the existing Codespace over authenticated SSH, with an isolated temporary copy and synthetic job; no production config, existing files, provider credentials or public ports were changed. Actual installed Blender rendered 12 CPU frames at 160x284, 12 fps. Controller initialization, Blender invocation, full video decoding and checkpoint succeeded; first and last frame hashes differed. A second invocation reused the matching video; a changed render request was refused. The temporary synthetic output was not retained. Hash difference alone does not prove visual or artistic quality. This test is not the requested final video.

Local tests `test_blender_stage.py`: 2/2; V9.4 controller `test_factory.py`: 7/7. Original asset/version pin in `v87_patch_manifest.json` was updated to include the additive modules; real V8.7 integration remains unverified.

## Not completed

Automatic selection and orchestration of Blender/Three.js/HyperFrames/Remotion/OpenMontage into one final film; additional scenes and externally authored trusted assets; independent creative review and audio review; shared bidirectional memory and actual subscription handoff; professional 30–45-second 1080x1920 voiced Shorts and iPhone link. Earlier component-level results remain in `docs/integration-checkpoint-2026-11-30.md`; do not present them as full integration. Existing OpenCode and FreeLLMAPI were not modified. No paid API was used.
