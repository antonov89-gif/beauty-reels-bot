---
name: graphify-memory
description: GRAPH-FIRST memory graph. Reimplementation of Graphify-Labs/graphify (Apache-2.0) in stdlib.
---
# Graphify Memory (GRAPH-FIRST)
- Build: `python3 scripts/studio/graph.py build` → graph.json (nodes: skills/agents/pipelines/
  episodes/characters/voice/templates/fixes/standards; edges explained).
- Query before research: `python3 scripts/studio/graph.py query <keyword>`.
- Exclude secrets/keys/tokens/passwords/large renders/temp files (enforced + tested).
- Rebuild after significant changes. Original graphify CLI NOT installed in Arena.

## V7.0 real implementation
- Implementation: graphify CLI 0.9.112 (graphifyy, Apache-2.0) + scripts/studio/graph.py adapter
- Launch: `graphify --help; python3 scripts/studio/graph.py build`
- Practical test: graph.json 39 nodes; graphify --help exit 0
- Auto-activation: auto: GRAPH-FIRST before scans
- Status: see TOOL_STATUS.json (honest: INSTALLED AND TESTED / CONFIGURED ONLY / BLOCKED / NOT INSTALLED)
