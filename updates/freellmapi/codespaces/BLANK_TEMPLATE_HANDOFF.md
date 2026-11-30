# Existing blank-template Codespace — FreeLLMAPI handoff (PARTIAL)

Date: 2026-11-30. No Codespace, repository, credential, model call, billing configuration or OpenCode setup was created or modified. V9.7 remains frozen. User reports `GEMINI_API_KEY` is saved as a Codespaces Secret with access to `antonov89-gif/beauty-reels-bot`; we did not obtain or inspect its value.

## Important scope mismatch

GitHub states that a personal Codespaces secret is accessible to codespaces created for repositories granted access, and **a Codespace created from a template must be published to a repository before it can receive such a secret**: https://docs.github.com/en/codespaces/managing-your-codespaces/managing-your-account-specific-secrets-for-github-codespaces#about-secrets-for-github-codespaces . GitHub's template publishing flow describes a new repository: https://docs.github.com/en/codespaces/developing-in-a-codespace/creating-a-codespace-from-a-template#publishing-to-a-repository-on-github . Merely cloning `beauty-reels-bot` into a template-created Codespace does not establish that GitHub will inject its Codespaces secret. Whether `special halibut` has already been published or otherwise has the secret is unknown; repository access alone does not prove this. The user prohibits creating a new repository or Codespace, and prohibits passing the key through Actions or chat. Do not publish, create, transfer, or weaken security to evade those constraints.

Arena's `gh codespace list` returned `[]` and the exact existing Codespace lookup returned 403 (integration access restricted). These results **do not prove** the Codespace is absent. The existing controller's earlier Actions runs reported success, but that does not establish current state, owner association, or secret presence.

## Prepared, not executed

The manual `freellmapi-gemini-probe.yml` workflow now offers `preflight` in addition to the two exact Gemini IDs. Preflight runs a tiny read-only script inside an already running Codespace and reports only whether the Codespaces marker and the secret are present, source-repository environment metadata if available, Python/SQLite versions and whether OpenCode is on PATH. It sends no model request, does not print a secret, and does not configure a service. Repository metadata in an environment variable is not authoritative proof of GitHub's secret-injection scope. It copies no credentials through Actions and does not explicitly create/start a Codespace. Its `gh codespace ssh` operation and secret injection in this user's existing Codespace are not verified. A compromised same-user process in the Codespace can still inspect its environment; guard access accordingly.

The workflow is manually dispatched only, and requires confirmation that both Codespaces and Actions usage are within free allowances. That confirmation is not automatic cost verification. GitHub's workflow-dispatch UI requires the workflow to exist on the default branch; this branch is a review branch and main has not been modified. After ChatGPT/Codex reviews and transfers the changes through the user's normal process, the iPhone UI can select **preflight** in GitHub Actions. No terminal command is needed from the user. If the Codespace is stopped, the workflow exits instead of explicitly starting it; SSH behavior during a state race is unverified. Do not run while paid compute may be charged.

Only if preflight proves the existing Codespace sees the secret, the same manual workflow can separately select `gemini-4-hydrogen` or `gemini-3.8-flash`. Each selection sends one short direct `generateContent` request with no retry, no other models, no Search or external tools, and prints status only. The code checks the secret before creating its local quota file. Local counters cover this probe's requests only, not all project usage, and do not establish the project's billing status; free quota and cost must be confirmed separately. Existing Codespaces Secret availability, direct requests, and a real Gemini response remain UNTESTED. Google Free-tier data terms apply.

If preflight reports no secret, stop. Under GitHub's documented template policy there is no verified way here to inject the existing secret into this unpublished template Codespace without changing the association or violating the user's no-new-repository / no-secret-transfer constraints. An already-associated repository may be checked via GitHub UI or by an authorized agent with Codespaces access; do not assume it exists, create one, or ask the user to reveal the key. This is a blocker that needs a user-approved supported environment or a change of constraints.

## FreeLLMAPI + OpenCode

An intended no-terminal approach is an isolated FreeLLMAPI service with a dedicated encrypted database and allowlisted Google models, plus an additive OpenCode provider entry, preserving all existing providers and backing up configs. Existing `policy.mts` is an offline prototype only: no independently enforced project-wide free-only guarantee, service lifecycle, OpenCode integration, phone interface, or real tool/JSON/coding tests have been validated. It must not be enabled as a paid-route security boundary. A no-terminal workflow is not yet available for deploying that integration safely. See `CODESPACES_CONTINUATION.md` for remaining work.

## Actual tests

Python unit tests 8/8 PASS (including no value disclosure and no filesystem state on absent key); workflow YAML parsed with existing YAML library; `py_compile` PASS. Tests use local/fake data and do not prove model inference, the user's secret, remote SSH or GitHub Actions functionality. Earlier isolated original-FreeLLMAPI policy test is unchanged. No Google inference call was attempted in Arena.

## Transfer to ChatGPT

Relative to `8bd7d34aad0729cdbf3adaa40c1982bf2df5d1ce`, exact changed/new files:

1. `.github/workflows/freellmapi-gemini-probe.yml` — modified, adds preflight.
2. `updates/freellmapi/codespaces/direct_probe.py` — modified, checks secret before state creation.
3. `updates/freellmapi/codespaces/test_direct_probe.py` — modified.
4. `updates/freellmapi/codespaces/preflight.py` — new.
5. `updates/freellmapi/codespaces/test_preflight.py` — new.
6. `updates/freellmapi/codespaces/HANDOFF.md` — modified, current-caveat pointer.
7. `updates/freellmapi/codespaces/SHA256SUMS` — refreshed.
8. `updates/freellmapi/codespaces/CONTINUATION_SHA256SUMS` — refreshed.
9. `updates/freellmapi/codespaces/BLANK_TEMPLATE_HANDOFF.md` — new.
10. `updates/freellmapi/codespaces/BLANK_TEMPLATE_SHA256SUMS` — new, hashes the other nine.

Review and preserve existing changes, workflows, secrets, agents and data. Never include secret values, auth files, databases, model responses, media or cached files in Git. The original FreeLLMAPI remains pinned at `6a5705a844b689d7138c5ca7891d7233de1fdce6`; it has not been installed or deployed into the user's Codespace by this change.
