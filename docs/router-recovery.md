# Router recovery and scope

The current base commit `36a6c2a97e4917216f4041625628bb742012c240` does not contain `scripts/studio/router.py`: it is missing from both its Git tree and the GitHub `main` contents response. The commit history visible in this checkout is shallow/grafted, so `git log --all -- scripts/studio/router.py` could not find it.

The original stdlib router is present in the PR #9 base branch `arena/756cdc9f-beauty-reels-bot` (and in the parent tree of PR #9 commit `a49829bb41f013cb4603d6a3e6074a2ec42459d6`). It was restored byte-for-byte from that parent—not rewritten as a second router. It reads the existing root `SKILL_ROUTER.json`, emits the skill IDs and canonical paths, and keeps the existing `max_skills_per_task` behavior. The PR's previous acceptance script failed because the current branch starts from a different, much smaller base tree than PR #9's base; it assumed that file had already arrived.

## Local acceptance

- Four task prompts route to their expected skill and canonical `.agents/skills/<name>/SKILL.md`.
- `.claude/skills/<name>/SKILL.md` files remain thin adapters, not duplicated canonical skill content.
- Existing Graphify builder sees the four skill nodes and router-to-skill edges.
- The local tests exercise merge-conflict non-publication and model-routing fail-closed behavior.

This checkout contains no agent definition files (`.agents/agents` or `.claude/agents`) and no live shared-memory state to reconcile. Agent compatibility is therefore verified only at the adapter/registry boundary; do not infer that live agents were discovered or synchronized.
