# Reviewed integration candidate — 2026-12-01

This candidate extends the existing independent-hardening branch; it is not a release or a change to the canonical main branch.

- Full factory base: 7c8e7a3b0ddf2464572849693b88cdf2954de64a (Arena 756cdc9f).
- Selected reviewed skill fixes: 92762bf825162b887dca86f5c157b6cd07f6d72a (Arena 45f57636). Four pinned skills, licenses, adapters, router existence checks, offline acceptance and reports only. No wholesale tree replacement. The older workflow, guardian, check-api and FreeLLMAPI runtime wrapper from this smaller branch were deliberately not imported: they must be reviewed against current runtime contracts separately.
- Independent hardening: 9705d68f3afb13ffd681d8c3c5aa2743369cc693. Existing strict memory merge and MP4 QC fixes retained. Eight local fixture tests rerun with matching Git blob hashes (Pillow, FFmpeg and FFprobe available in ChatGPT's local environment). These do not validate real media quality or live memory.
- Connect four skills to the existing union and autoactivation, classify external upstream instructions separately from Arena-authored skills, preserve the historical Agent Reach reference but do not activate it. Update cached graph for these selected skills. No original agent or runtime is removed.
- The owner has not designated a new release branch. main remains authoritative for merged history; this is a candidate for future full-base review only. Do not import private Codespace state or reset a working checkout.

Run in a disposable checkout: python3 scripts/studio/verify_added_skills.py; python3 -m unittest discover -s tests -p 'test_added_skill_activation.py' -v; python3 -m unittest discover -s tests -p 'test_independent_hardening.py' -v. The complete combined checkout and new activation regression suite have not been executed in ChatGPT's environment (network unavailable). Git object readback and structural checks are not functional tests.

Production gate remains closed: no Codespace start, paid API, live provider requests, automatic install, browser login, daemon or credential changes. OmniRoute remains blocked pending an independently verified runtime cost boundary; OpenCode hang root cause needs read-only live evidence. Do not merge to main or deploy before review.
