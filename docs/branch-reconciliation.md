# Arena branch and checkout reconciliation

Checked 2026-11-30 via GitHub branch/commit/tree APIs; no branches were changed or merged during this inspection.

## Evidence

| Ref | Commit | Recursive Git tree entries | Observation |
|---|---|---:|---|
| `main` | `36a6c2a97e4917216f4041625628bb742012c240` | 16 | The current canonical merged branch has a deliberately small tree; it does not contain `scripts/studio/router.py` or the factory runtime. |
| `arena/756cdc9f-beauty-reels-bot` | `7c8e7a3b0ddf2464572849693b88cdf2954de64a` | 636 | PR #9 base; contains a much larger, unmerged working tree. |
| `chatgpt/skills-runtime-ready` | `e27e26eff538ae00d424e9236f533aadfc080201` | 678 | PR #9 head, based on the Arena branch rather than `main`. |
| `chatgpt/find-skills-integration` | `622c0718be83d8d68c46e8a82458a4dca8176069` | 672 | Another independent full-tree integration line. |
| `arena/a6df2069-beauty-reels-bot` | `2bec0866dc72b9b82cd3577f742a16a8073d823c` | 22 | An earlier Arena session branch. |

This checkout is a shallow clone (`.git/shallow` contains the base commit). GitHub's `main` itself has 16 files, so this is not just a sparse-checkout pattern hiding files: the missing files are absent from that commit's tree. Arena sessions have unique `arena/<session-id>-beauty-reels-bot` branches; independent agent PRs can target different refs. PR #9 targets `arena/756...`, not `main`, while this session is explicitly based on `main`.

## Source-of-truth policy

- `main` is the authoritative source for **merged** product history and release state.
- An active Arena/agent branch is a proposal, not a canonical source, even if its tree is larger or newer.
- Do not copy a 600+ file tree wholesale into this branch or reset/rebase to it: that risks importing stale code, replacing current files, and losing the ancestry needed to review it.
- Reconcile by feature-level PRs into one declared integration branch, after checking the common base, file-level diffs, tests, secrets and ownership. Merge the integration PR into `main` only after owner approval; then all future Arena sessions should branch from the refreshed `main`.
- Preserve full history by merging/rebasing reviewed commits, not by replacing the directory tree. For future forensics, use a non-shallow/full-history clone or fetch the exact commit/ref needed. The current shallow checkout explains why `git log --all` could not find the router; the exact source blob was recoverable from PR #9's parent tree.

The repository does not itself declare whether the 636-file Arena branch is the intended product base or a snapshot assembled from other work. The owner should designate an integration branch before bulk reconciliation. Until then, do not treat it as the single source of truth or merge it implicitly.
