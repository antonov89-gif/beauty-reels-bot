# Production schema-2 recovery completed; managed migration safely blocked

Owner authorization: review commit `18fdc75bbc4ec428de26ba0ccf11f836485b33ad`, plan SHA-256 `d0ab4bad90cb9663a8832e104a6aa50f0ccf65c833e303777a368321467c52b9`. Schema-1 authorization is cancelled.

## Completed production operation

Actions **47100603575** passed, using adapter revision `df11e404c71e6c9ffa0348e8876784e1e03e9e2d`. The new privileged transport/controller path was first verified on the private isolated database copy by **47100376977**; the previous projection test **47097448940** remains the proof that this exact plan produces seven output-error results.

Production receipt:

```
status=passed
changed_parts=7
new_events=7
plan_sha256=d0ab4bad90cb9663a8832e104a6aa50f0ccf65c833e303777a368321467c52b9
backup_manifest_sha256=10ce7c63d9a018d9bb6c1c61718276531007fca69738b8496767f12e4b470810
```

Fresh verified database/state/artifact backup and recovery evidence:

`~/.local/state/opencode-rollout/47100603575/`

The controller checked exact preimages and parent evidence, all-context idleness, absence of queued work/PTYs/related executors, and retained the controller/guardian exclusion and independent admission fence. Only native authenticated PATCH endpoints were used. Full original_state and partial_output were preserved. Historical events, parents, unrelated rows/tables and protected files matched the fresh backup; SQLite integrity and authorization passed. No direct SQLite mutation, original tool replay, inference request or database-file rollback occurred. Private data stayed inside Codespace.

## Next operation stopped without binary mutation

The first orchestration attempt **47100893784** stopped at its receipt gate because it still referenced the schema-1 receipt hash. That glue error was corrected to the approved schema-2 hash without relaxing any condition; it never reached migration.

The actual migration attempt **47101179110** refused:

`A backup source includes the controller folder`

This was before guardian replacement, managed-copy creation, admission fencing for migration, journal creation or server shutdown. Its transaction directory contains only result.json. No rollback of user data was attempted or needed.

Read-only evidence run **47101787589** independently confirmed:

- 135 sessions; seven schema-2 interrupted errors; zero pending/running tools; SQLite quick_check OK.
- Existing OpenCode pid 189, still original executable SHA-256 `aab0a58cd7fc5a1f17495b76c08e79989d331653d8b63156aca2f6e9e36d1173`, mode 0755, nlink=2.
- Managed executable absent.
- Existing guardian unchanged: `0128e0101c7199d5828bea7b41b24685298624b86f78e9e84b4c8563f3c9058d`.

Private report: `~/.local/state/opencode-archive-diagnostics/47101787589/report.json`.

SHA-256: `81837a4340fddb795da97d891c2f4cbb732ea33b8cd8f15154727bda700bd9bb`.

## Exact cause and next safe correction

The only overlapping source is the skills scope, path `.` resolving to `/home/codespace`. It originates from the virtual `customize-opencode` skill location `<built-in>`: the collector applies Path(location).parent and inadvertently treats that sentinel as a physical directory. The recursive-backup check is correct and remains enabled.

The next minimal correction must distinguish that known built-in sentinel from physical skill files. Keep the built-in in the API inventory comparison; do not include a fictional on-disk source for it. Preserve and validate every real skill path; unknown/missing/relative physical paths must still fail. Test this distinction and backup scope on a private copy before resuming migration. Do not exclude a real memory directory or the controller from an otherwise valid user-data source to hide the conflict.

Per the owner's instruction to stop on unexpected state, no further live migration/install/restart was attempted. Signed package 46990012307 was not rebuilt or installed. The one controlled Codespace stop/start, post-install service/mobile checks and Arena integrations remain pending behind this backup-path correction and subsequent successful admission.
