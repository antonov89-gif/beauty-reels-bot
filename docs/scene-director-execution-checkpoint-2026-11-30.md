# V9.4 Scene Director — real GLB execution checkpoint

## Implemented

The existing `v94-scenes/1` planner accepts a `trusted_glb` character scene with exactly one local, hash-pinned, self-contained GLB and an optional named rig action. It selects Blender; unknown controls or nonimplemented features remain blocked. The existing factory's `scene-render` invokes Blender for one eligible scene; `scene-run` preflights an entire eligible plan, renders each scene, writes hashed clip checkpoints and assembles them through the previously integrated original pinned OpenMontage/FFmpeg path. Repeat runs reuse matching clips and sequence. Unsupported engine, audio, extra scene properties or transition requests are refused before rendering; no unsupported feature is silently simulated.

Blender imports the real GLB, preserves its imported node-based materials, selects an existing armature action, adds studio lights and a moving camera with depth of field, renders frames on CPU, and verifies encoded dimensions, frame count and full decode. The GLB path must stay inside the job; symlinks, changed SHA-256, external resource URIs, malformed headers and assets larger than 250 MB are refused. This is **not a sandbox for untrusted 3D files**. Blender's `--disable-autoexec`, clean environment and these checks do not rule out vulnerabilities or network access in the application; use explicitly trusted local assets only. HDRI, external references, GLTF/FBX, general scene controls, multi-action rigs and production-quality grading are not implemented.

## Actual isolated tests

- `46515128503`: real `Fox.glb` loaded in original Blender, selected `Walk`, imported armature, verified pose matrices differed, rendered 12 frames 160x284 at 12 fps, fully decoded, reused cache and refused a modified asset.
- `46515466225`: one `scene-run` automatically rendered two real rigged scenes (`Walk`, `Run`) and joined them via original OpenMontage and FFmpeg; both rig poses moved; all 24 frames decoded; both scene caches and sequence were reused on repeat. Test ran in a temporary isolated job with an isolated clean original OpenMontage checkout; output was temporary, silent, and not a professional production or creative quality assessment.
- Local unit tests: GLB stage 3/3, Scene Director 7/7, V9.4 controller 7/7. These do not prove unsupported functionality.

Fixture: Khronos Group glTF Sample Assets, `Models/Fox/glTF-Binary/Fox.glb`, Git blob `1ef5c0d05658caea339680fe581aa2c8302b3365`, SHA-256 `d97044e701822bac5a62696459b27d7b375aada5de8574ed4362edbba94771f7`. According to upstream `Models/Fox/metadata.json`: model by PixelMannen, CC0-1.0; rigging and animation by tomkranis, CC-BY-4.0; glTF conversion by @AsoboStudio and @scurest, CC-BY-4.0. Source: https://github.com/KhronosGroup/glTF-Sample-Assets/tree/main/Models/Fox . Asset downloaded only for tests, not committed or retained as a deliverable; any reuse must comply with attribution and license terms.

## Still blocked / not done

Scene Director is not yet a four-engine autonomous orchestrator: Three.js, HyperFrames and Remotion execution are not connected; GLTF/FBX, HDRI, user-directed lighting/camera, lip-sync and reference-style transfer are not implemented. Existing Kokoro/Whisper speech stages are not connected to `scene-run`; audio requirements deliberately block the run. Automatic independent critique, selective repair and professional 30–45 second 1080x1920 30 fps English-voiced output are not verified or produced. No video link is supplied. No Kimi, paid API, private user assets, OpenCode settings or memory were touched.
