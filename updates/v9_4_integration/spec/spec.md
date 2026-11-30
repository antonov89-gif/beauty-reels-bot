# Feature Specification: V9.4 integration controller

**Feature Branch**: current Arena branch; no new branch was created. **Status**: Partial.
**Input**: User requests task-driven production, original tools, recovery and no paid calls.

## User Scenarios & Testing

### User Story 1 — Recoverable agent handoff (P1)
A user provides a topic or local reference. A job persists input hashes and a structured handoff to the current agent. Independently test initialization, handoff, plan acceptance and integrity drift.

### User Story 2 — Reference cut (P1)
Given trusted local reference media and verified original simcraft/OpenMontage installs, extract shot boundaries, produce an executable cut plan and apply it through the original FFmpeg-backed stitch operation. Independently test against existing video in an isolated network namespace. This is not original visual generation or semantic style transfer.

### User Story 3 — Cross-session recovery (P2)
Given a stopped job, restore its state, validate input/output hashes, and refuse silent overwrites. No automatic reinstall, credentials, payments, or publication. Test changed inputs and already-existing outputs.

## Requirements

- Original tool provenance and scope must be recorded; failed dependencies must remain BLOCKED.
- External generation and publication are always opt-in; a free model is not presumed available.
- Never run arbitrary LLM-generated code outside a verified sandbox; network namespace alone does not restrict filesystem access. Trusted local media only in this patch.
- Keep existing V8.7/V9.x untouched; no claim that unavailable V8.7 factory has been merged.
- Production readiness requires actual script generation, render, edit, human authenticity and quality checks.

## Success Criteria

Controller demonstrably preserves a job, emits a handoff, validates plan structure, and executes one verified real reference-cut pipeline. Functional full topic-to-film autonomy, professional QC, and cross-platform recovery are separate outstanding criteria.
