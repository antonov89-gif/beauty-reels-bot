#!/usr/bin/env bash
set -euo pipefail

output="${1:?Package destination is required}"
run="${PACKAGE_RUN_ID:?Package run ID is required}"
expected="${PACKAGE_SHA256:?Binary SHA-256 is required}"
[[ "$run" =~ ^[0-9]{1,20}$ && "$expected" =~ ^[0-9a-f]{64}$ ]]
repo="${GITHUB_REPOSITORY:?Repository is required}"
workflow=.github/workflows/opencode-codespace.yml
source_json="$(gh api "repos/$repo/actions/runs/$run")"
sha="$(jq -er --arg repo "$repo" --arg workflow "$workflow" '
  select(.conclusion == "success" and .event == "workflow_dispatch" and .path == $workflow
      and .head_repository.full_name == $repo and .head_branch == "chatgpt/opencode-stability-engine-review")
  | .head_sha | select(test("^[0-9a-f]{40}$"))' <<< "$source_json")"
mkdir -p "$output"
gh run download "$run" --repo "$repo" --name opencode-linux-x64-1.19.6 --dir "$output"
test -f "$output/opencode" && test ! -L "$output/opencode"
printf '%s  %s\n' "$expected" "$output/opencode" | sha256sum --check
gh attestation verify "$output/opencode" --repo "$repo" --signer-workflow "$repo/$workflow" \
  --source-digest "$sha" --source-ref refs/heads/chatgpt/opencode-stability-engine-review \
  --deny-self-hosted-runners
jq -e --arg run "$run" --arg sha "$sha" --arg expected "$expected" '
  .workflow_run == $run and .review_commit == $sha and .binary_sha256 == $expected
  and .version == "1.19.6" and .target == "linux-x64-glibc"
  and .upstream_commit == "f4e363c8295fa90a03dddc451882fffe8fbce357"
  and .offline_catalog_sha256 == "5645afa335b00c0329a7779c71ca216ccb33c2af71d1c39f74740158ddd6aa08"' \
  "$output/provenance.json" >/dev/null
chmod 0700 "$output/opencode"
test "$("$output/opencode" --version)" = 1.19.6
echo "Package $run, artifact SHA-256, GitHub attestation and OpenCode 1.19.6 verified."
