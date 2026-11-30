# Implementation Plan: V9.4 master integration

**Branch**: current Arena branch | **Date**: 2026-11-30 | **Spec**: `spec.md`

## Summary

Preserve existing engines; use a thin stateful controller and explicit agent handoff. Original Simcraft analysis drives bounded shot trims followed by original OpenMontage VideoStitch. Test original HyperFrames and guarded Remotion independently. Keep provider use, model execution and publication behind explicit policy gates.

## Technical Context

Python 3.11, Node 22; JSON state with SHA-256, existing tools and local paths, Linux user/network namespaces. unittest plus real local integration probes. CPU-only and no credentials. `fcntl` and `unshare` make the current implementation Linux-specific. Model/renderer cross-machine identity is not yet complete.

## Constitution Check

No paid calls, GPU, Kimi, unapproved publication, TLS bypass, overwrites, or changes to existing V8.7. Real testing is necessary; partial reports are not end-to-end approval. AGPL and Remotion licensing require review.

## Project Structure

`updates/v9_4_integration/factory.py`, `COMPONENTS.json`, `tests/`, `QUALITY_REPORT.md`, `SESSION_MEMORY.md`. Existing V9.x sources remain the render implementations.

## Outstanding

Agent plan is validated and saved but not automatically rendered as arbitrary scenes. True topic-to-film orchestration, semantic reference analysis, user confirmation interface, full tool interoperability, advanced rendering controls, human QC, and cross-platform persistence remain open.

This document follows the original Spec Kit 1.4.5 generated plan/spec templates. The assistant authored it manually; no Spec Kit LLM command or alternate branch was run.
