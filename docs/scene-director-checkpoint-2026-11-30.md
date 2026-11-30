# V9.4 Scene Director checkpoint

## Implemented

`factory.py scene-director` compiles `v94-scenes/1` JSON with frame timing, scene kinds and fields for characters, environment, materials, lighting, camera, animation, transitions, sound, text, voice, subtitles, soundtrack and asset declarations (GLB/GLTF/FBX/HDRI with hashes). Original scene requirements are preserved in the private job's `scene_plan.json` with a state hash. The current deterministic planner selects a preferred engine based on scene kind, not model calls. This is a **planning format**, not proof that all properties can be rendered. Unsupported asset import, rigging, camera/material instructions, sound, text and automatic dispatch are marked BLOCKED rather than silently claimed. Only the existing built-in Blender scene adapter is presently available; the older Three.js renderer exists separately. HyperFrames and Remotion are preferences, not director-connected renderers.

`factory.py scene-assemble` stitches **pre-rendered, caller-supplied, hash-checked clips** in scene order using the original pinned OpenMontage `VideoStitch` at `2e003e65fa99a0f329478a2c1cdcf26bc481933a` and FFmpeg, verifying clean source, provenance, clip IDs, frame counts, dimensions and fps. It creates a checkpoint and validates the entire sequence by decoding; matching results are reused, changed inputs refused. Only cut transitions are implemented; other requested transitions are blocked. The current assembly is silent and does not implement voice, Whisper, subtitles, sound design, visual review or autonomous scene rendering. It requires trusted local executables, source and media. This environment-cleaned process is **not a network or untrusted-media sandbox**.

## Real test

Actions run `46514207291`: existing Codespace over authenticated SSH; temp isolated source and temporary synthetic job. The controller selected and rendered 12 Blender frames at 160x284, 12fps, generated a second 12-frame FFmpeg test pattern and assembled them with the original OpenMontage tool. Output 24 frames passed ffprobe and full decode; checkpoints and cache reuse succeeded. The second clip was **not** produced by Three.js, HyperFrames or Remotion. Output was temporary and contained no audio. This is a functional mixed-clip assembly test, not the requested 30–45 second production test or professional video.

The first assembly run `46513736943` correctly refused the existing OpenMontage checkout because it contained a `.env`; retry used a temporary clean clone of local Git objects, without copying that file or modifying the existing checkout. Local scene-director tests 6/6, controller tests 7/7. No Kimi or paid API was called; existing OpenCode, memory and FreeLLMAPI were not modified.

## Remaining

Actual automatic multi-engine dispatch and scene-specific artistic control; safe imported GLB/GLTF/FBX and rigged animation; HDRI/PBR mapping; crossfades and other transitions; integration of English voice, Whisper, captions, SFX and independent visual/audio QA; production-size 30–45 second 1080x1920/30fps E2E MP4 and private iPhone link. Existing local voice and other tools have prior partial test evidence but are not connected to this scene sequence. No professional quality verdict is justified.
