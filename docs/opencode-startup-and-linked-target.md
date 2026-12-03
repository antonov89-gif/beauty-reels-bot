# Existing startup recovery and multiply-linked installation target

The existing startup chain was restored by run 47017399370, without replacing
the OpenCode binary. Session count 135, shared-memory snapshots 7, saved server
authorization bytes unchanged. FreeLLMAPI /v1/models returned protected HTTP 401;
OmniRoute /api/health returned HTTP 200.
Verified private backup:
~/.local/state/opencode-startup-backups/47017399370/
Manifest SHA256 eed42ef69b03b7283eec7990f013ac82090114c60fc66457961155cf6bd2e9a4.

Root causes: user systemd is a no-op compatibility wrapper; no lifecycle hook
called the existing guardian; interactive Bash is not container startup. The old
recovery entrypoint interpreted ss's successful exit as evidence of a listener.
It also contained a latent public-port publication path. Existing launcher and
recovery entrypoint were corrected, duplicate interactive launch blocks removed,
and the existing ssh-init entrypoint now invokes that user recovery path once.
No new guardian, timer, keepalive, auth setting or public port was introduced.

Existing guardian after repair SHA256:
0128e0101c7199d5828bea7b41b24685298624b86f78e9e84b4c8563f3c9058d.
Existing native startup entrypoint after repair SHA256:
a4574594c615e98cc01ed4dd5515fbf920e4a04502ebf793b4b1f07365512077.
Actual next container-start validation remains pending; isolated native-hook tests passed.

## Installation remains blocked safely

Run 47018002274 stopped at check_target before a journal/backup or executable
switch. Private investigation run 47019372294 identified:
- executable /usr/local/share/nvm/versions/node/v24.22.2/lib/node_modules/opencode-ai/bin/opencode.exe
- uid 1000, gid 995, mode 0755, nlink 2
- SHA256 aab0a58cd7fc5a1f17495b76c08e79989d331653d8b63156aca2f6e9e36d1173.

The unchanged maintenance helper requires a singly linked, user-owned target.
This safety rule is retained. No chmod, chown or hard-link detachment was applied.

## Proposed owner-reviewed extension (not applied)

1. Preserve the multiply linked npm package unchanged. Create a new ordinary
   user-owned, single-link copy of its exact original ELF bytes at
   /home/codespace/.local/share/opencode-managed/opencode (private parent 0700).
2. Verify exact original SHA256, ELF version, owner, attributes, single-link count
   and sufficient free disk. Use a fresh consistent full backup, including all
   sessions and complete shared memory, prior to the managed transition.
3. Under the tested admission fence and proven all-project idleness, gracefully
   transition the existing server to this byte-identical original executable.
   Modify only the existing guardian's selection of that explicit managed path.
   Keep the old npm executable and both of its hard links intact as controls.
4. Validate authorization, full state, Skills/agents/MCP and unchanged project
   configuration. On failure restore the prior launch selection and process,
   preserving user data. No new guardian or component reinstall is needed.
5. Then use the already approved bootstrap procedure and signed package
   46990012307 against the ordinary managed target, with its original strict
   check_target unchanged. Save the actual original managed executable for rollback.
6. After success and an all-project idle check, validate the installed native
   startup hook on one normal stop/start of this existing Codespace. This affects
   the whole Codespace, so include it in the explicit owner authorization.

The isolated linked-target review tests real original and signed ELF files,
preserves both original hard links, and verifies apply/rollback through the
unchanged helper. It is a proof of the filesystem approach, not authorization
to migrate the live process or a substitute for testing that transition.

Owner authorization is required before changing the live executable selection
and before deliberately stopping the whole Codespace. The prior approval remains
valid for the exact package and procedure, but does not silently waive the
multiply-linked target protection.
