---
name: voice-lipsync
description: ElevenLabs/Lumean voice + Whisper/forced alignment + lip-sync verification.
---
# Voice & Lip-Sync
- Locked voice: VOICE_LOCK.json (ElevenLabs Young Heir + French accent). Never change silently.
- Stack (documented): ElevenLabs, Lumean, Voice Director/Acting, Multi-Speaker,
  Whisper/WhisperX, Forced Alignment, Phoneme Lip Sync, SyncNet, AV Sync.
- Check every clip separately: `python3 scripts/studio/lipsync_check.py <clip.srt> [duration]`
  (SRT timing; full AV sync NOT VERIFIED without ffmpeg/Whisper host).
- Fix lip lag locally (re-time phrases, never word-slice). Ask before every TTS (paid).

## V7.0 real implementation
- Implementation: scripts/studio/lipsync_check.py + faster-whisper 1.2.1 + ffmpeg 7.0.2
- Launch: `python3 scripts/studio/lipsync_check.py <video> <srt>`
- Practical test: gray.mp4 → NOT VERIFIED (HF blocked), subtitle PASS separately
- Auto-activation: auto: pipeline gate 14
- Status: see TOOL_STATUS.json (honest: INSTALLED AND TESTED / CONFIGURED ONLY / BLOCKED / NOT INSTALLED)
