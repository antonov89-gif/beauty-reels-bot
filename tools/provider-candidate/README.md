# Separate OpenCode provider-alias candidate (build only)

The owner approved a separate build and signature on 2026-12-04. No install, Codespace stop/start or content-factory integration is authorized by this workflow.

The accepted control is package 46990012307 (source d224247d3eb13ef52a10d114df48c66631fff440), ELF SHA-256 938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478. Its two source patches and the complete accepted build recipe are verified against immutable Git blob IDs. The generic current-branch recipe is deliberately not used as the combined-package base.

The new recipe adds only the approved provider alias collision patch (SHA-256 86a21e8884e035d29f2eb92a1f0e838742d45f26f94e5c85e1f3fdabac51769b), plus actual-implementation regression tests. The official 1.19.6 source commit, stock binary, Bun 1.4.4, frozen lockfile and embedded catalog retain the accepted pinned identities.

Mandatory matrix: all original package regressions, current controller tests, complete opencode and core Linux test trees, both package typechecks, and compiled old-control-to-new-candidate API/SQLite/file preservation on a synthetic 135-session fixture. Tests compare complete model metadata/prices and both alias insertion orders, preserve 17 physical fixture Skills and seven fixture memory snapshots, run native shell/SSE/PTY/WebSocket/MCP/auth checks and retain real price changes. Fixtures are not copies of the owner's sessions or tools. Existing upstream skips (for platform or optional live integrations) are recorded; no new skip is introduced to hide a failure.

Regression commands have loopback only, no external network and no provider credentials. Setup downloads only pinned public source/build dependencies and the already-signed private repository artifact. The workflow has no Codespace token and no deployment command. It uses the existing standard Actions runner and existing included quota; it does not change billing, buy credits or use alternate paid runners.

Successful output is a new uniquely named artifact, SHA256SUMS, provenance.json, SOURCE_MANIFEST.json, all three patches, regression reports, and a portable Sigstore attestation bundle. The binary and evidence manifests are signed with GitHub OIDC build provenance and verified against this exact workflow and source commit before publication. Original control artifacts are read-only.

The Safari checklist is docs/opencode-safari-private-check.md. Server health and automated loopback sockets are not an owner iPhone Safari result. Candidate Safari testing remains impossible before separately approved future installation.

## First full run and test-environment correction

Run 47312272167 did not sign or publish a candidate. Both typechecks, previous compiled stability regressions, and the new compiled 135-session preservation/catalog/socket fixture passed. The full source trees reported 13 opencode and five core failures, including unavailable ripgrep, incorrectly disabled bundled plugin hooks, and the source UI fallback described below. No alias regression test failed. Python discovery selected zero hyphenated test modules and was also rejected.

The corrected harness prefetches the official upstream-required ripgrep 15.1.0 archive (SHA-256 1c9297be4a084eea7ecaedf93eb03d058d6faae29bbc57ecdaf5063921491599) into a runner-local PATH before isolation; it does not install anything in Codespace. Full source tests retain their normal bundled plugins, with provider keys removed and external network still unavailable. Existing hyphenated controller modules are explicitly loaded and zero selection is fatal. The controller fixture uses the same immutable 5715903740a571f8b1fe2452b09d768cd6c5f378 helpers as the reviewed workflows, verifying four Git blob IDs before staging a temporary copy; its 44 unit tests do not rerun historical private-plan operations. Five standalone integration/private-plan harnesses are listed separately and are not counted as unit tests.

Run 47314965425 passed 1,097 core tests and 3,658 opencode tests, with one opencode failure: the unchanged logging test requests `/status`, a Web UI fallback. In source execution the build-only `opencode-web-ui.gen.ts` module is absent, so `serveUIEffect` fetches https://app.opencode.ai and returns 500 with external test networking disabled. The dedicated diagnostic checks both accepted source and alias source without the generated module (expected 500), then with the real already-built UI assets (expected 200). No HTTP response or auth is mocked; a test-only Bun resolver supplies the actual `packages/app/dist` files corresponding to the build's virtual UI module. The compiled ELF also must serve an authenticated index.html byte-for-byte identical to that built file. Complete upstream tests use this same actual UI asset resolver and retain every original assertion.

No production source other than the approved one-line alias fix, test assertion, model price or preservation comparison was relaxed for these corrections. The complete mandatory matrix is rerun after each failed gate. Signing remains blocked unless all seven mandatory matrix rows and original regressions pass.

## Published candidate

Build 47318627591 at 7a9402a82b407614ac5b14dcce0c3d00204bb21f passed every mandatory gate. ELF SHA-256: `f11ae45d77fb9f222b54a391f928dd1fd0743f8c571495f055fc5224566180cf`; candidate artifact 15831394560; Sigstore/GitHub build attestation 76323404. Both full backend source suites passed (3659 opencode, 1097 core), as did 44 controller units, 11 original Python checks and actual-ELF regressions. There are 28 original upstream skips and one TODO.

Independent run 47320315609 downloaded the artifact and verified the ELF hash, all four signed subjects, exact source manifest and retained patches. See `docs/opencode-provider-candidate-results.md` for complete evidence, hash identities and test scope. The new candidate is not installed. Do not repeat a build, deployment, Codespace cycle or historical repair without a new technical need and the applicable authorization.
