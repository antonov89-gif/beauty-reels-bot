# V8.7 add-only readiness package

Target reported by owner: `antonov89-gif/youtube-content-factory` PR #1, HEAD `461c1f7300d398164bba39261fe52518c14933f8`. Arena's GitHub integration could not read the PR (403), so this is **NOT verified against the real V8.7 tree**, and the claimed HEAD has not been independently confirmed. This is not a patch of V8.0 over V8.7. Review the full update and compare it with the real repository before deployment. Existing tools, skills, agents and memory are not intentionally touched; actual compatibility remains unverified.

## What changes
`install.py` only creates `.unified-v87/` with four new files. It checks the exact target HEAD, hashes of every payload file, and refuses existing conflicting content or symlinks. No automatic branch change, overwrite, deletion, Git commit, dependencies, credentials, hooks or network access. A repeat with identical files is a no-op; an incomplete/concurrent install or modified files causes a stop for human review. The installer does not provide an independent backup. Perform and verify a full secure backup including untracked files before use; test twice on a disposable copy of the real V8.7 first. Do not deploy if the namespace already belongs to someone else. The check verifies HEAD, not the contents of other dirty/untracked files; inspect the checkout first. Do not run concurrent installers.

## Apply / rollback
From the factory host, after reading all files and verifying `manifest.json`, backed-up repository, and target HEAD, run:

```sh
python3 /path/to/v8_7_safe/install.py --repo /path/to/youtube-content-factory
python3 /path/to/youtube-content-factory/.unified-v87/doctor.py
python3 /path/to/youtube-content-factory/.unified-v87/router.py --task 'analyze a reference video and plan a short'
```
To roll back, first compare each installed file against the package manifest; only after explicit review, remove the installed namespace if it still contains exactly the four package files and no user data. Never blindly remove it or existing factory files. On a partial install review each file manually. Installer integrity hashes detect accidental corruption, not malicious replacement of both manifest and payload; verify Git commit/source independently.

## Sessions and recovery — not yet automatic
`session-guidance.md` is a proposal, not a hook. Codex and Arena must be verified in real fresh sessions after a maintainer reviews and integrates the guidance through their actually supported startup mechanisms. Existing AGENTS.md, hooks, permissions, auth and memory are never changed by this package; no universal activation is asserted.

Diagnostics check RTK via `rtk gain`, FFmpeg via a local one-frame operation and Spec Kit/ffprobe via version commands. Whisper inference, FreeLLMAPI, OpenMontage, Graphify and Context Mode remain unverified. The report is deliberately conservative, and a version probe is not an end-to-end functional test. For blocked tools inspect the V8.7 documentation and original upstreams and use its existing recovery mechanism if safe; do not reinstall working tools. FreeLLMAPI must pass a real upstream service/database test; RTK requires the `rtk-ai/rtk` binary and `rtk gain`, not a namesake; Whisper requires a locally available genuine model and actual inference; FFmpeg/ffprobe require real local media tests; Spec Kit requires a real spec workflow test. Retain TLS checks. Automatic dependency installation/recovery is not implemented: doing it against an inaccessible, unreviewed base would risk conflicting with existing tools.

## Local media smoke test
Use only licensed reference, pre-existing script, storyboard, visual video, narration audio, and SRT; never send inputs to a remote model. No paid calls or publishing. A new output directory is required. Example:

```sh
python3 .unified-v87/shorts_test.py --reference /data/reference.mp4 --script /data/script.txt --storyboard /data/storyboard.txt --visual /data/visual.mp4 --voice /data/voice.wav --subtitles /data/captions.srt --out-dir /data/new-test --seconds 30
```
Needs system ffmpeg, ffprobe, libx264, AAC and libass subtitles support. Generates an MP4 and hash report; on errors partial output can remain. This tests only local assembly, not generation or end-to-end multi-tool cooperation. It does not establish subjective video quality or subtitle synchronization. Do not label E2E VERIFIED without actual reference analysis, authored script/storyboard, visual generation/animation, voice generation, editing, subtitles and human quality review with evidence for every stage. Obtain explicit approval separately before each paid generation.
