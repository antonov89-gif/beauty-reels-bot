# Skill backup scope: minimal correction and deployment checkpoint

## Correction

The exact `<built-in>` location is now a virtual source. It is never converted to Path, and `customize-opencode` remains in the full per-project Skill inventory and availability comparison.

Every other location must be an absolute path without traversal to an existing regular file. Its physical parent is validated; missing/malformed locations, special files, recursive links and symlinks escaping that directory fail closed. Safe directory aliases stay in the manifest scope so their link identity is fingerprinted by the existing backup mechanism. Controller overlap is rejected in both directions, while the original recursion guard remains in place.

The change is applied narrowly to staged copies of the pinned bootstrap collector and managed controller. Original review sources, transaction/rollback logic, signed binaries and existing backups are retained. The runtime patcher refuses unrecognized source anchors. No new engine or supervisor was introduced.

Files:

- `scripts/opencode-skill-backup-scope.py`: virtual/physical classification and boundaries.
- `scripts/patch-opencode-skill-scope.py`: exact-anchor integration into the previously approved sources and transport staging.
- `scripts/check-opencode-skill-scope.py`: live read-only coverage comparison.
- `tests/test-skill-backup-scope.py`: ten focused regressions.
- Scope-check and approved-deployment workflows: require the passing collector revision before deployment.

## Targeted validation

Passing run **47105504420**, revision **f62a313e05f46be162b20415a4cb80b30c201013**.

Ten tests cover the exact builtin sentinel, unchanged builtin inventory, valid physical files, malformed/relative/missing/directory/traversal locations, safe internal aliases, safe directory-alias preservation, escaping symlinks, cycles, special files, and controller overlap in both directions.

Read-only checks in the existing Codespace confirmed:

- Four available project contexts each expose 17 Skills.
- All 16 unique physical Skill files are covered by 16 physical backup roots.
- `customize-opencode` stays available as a virtual Skill.
- No physical Skill is dropped.
- Memory, project, configuration, assets and previous-patch scopes are identical before/after this classification fix.
- The resulting backup roots are disjoint from the controller state directory.

No restored tool call was rewritten or repaired again. No model inference, binary rebuild, component reinstallation, public-port change or authorization change occurred.

## Real migration attempt and automatic rollback

After successful admission, Actions **47105817490** took a verified backup, created the byte-identical managed copy, switched the existing guardian and started that copy. The subsequent full session/tool-state comparison refused the transition with:

`Managed copy does not preserve the complete session and tool state`

The existing rollback restored the original guardian and original npm executable launch. No database backup was copied over the working database. No signed-package installation or Codespace host stop/start followed this failure.

This is a new validation blocker, distinct from the resolved `<built-in>` recursion defect. The controller did not retain the detailed failed candidate API inventory, so the exact differing route/field has not been established. Do not infer a cause or relax the comparison. Further targeted diagnostics are required before another live transition.

## Independent post-rollback evidence

Read-only run **47107045455** passed; private report:

`~/.local/state/opencode-archive-diagnostics/47107045455/report.json`

SHA-256: `df719a99229d017fb167844f7fb6e7b361d54ea195882d1b31b766c51c6e26fe`.

Confirmed:

- Authenticated health and anonymous rejection remain correct.
- Original server pid 27580 runs `/usr/local/share/nvm/versions/node/v24.22.2/lib/node_modules/opencode-ai/bin/opencode.exe`.
- Original ELF SHA-256 `aab0a58cd7fc5a1f17495b76c08e79989d331653d8b63156aca2f6e9e36d1173`, nlink=2.
- Managed copy exists at the approved location, with the same stock SHA-256 and nlink=1, but is inactive.
- All session database table snapshots equal the pre-migration backup; 135 sessions remain.
- Protected file fingerprints equal the pre-migration backup.
- 17 Skills are available, including `customize-opencode`.
- Guardian restored to SHA-256 `0128e0101c7199d5828bea7b41b24685298624b86f78e9e84b4c8563f3c9058d`.
- Journal is not committed; recovery evidence is `original-restarted`.

Verified migration backup directory:

`~/.local/state/opencode-rollout/47105817490/`

| Object | SHA-256 |
| --- | --- |
| Database backup | `1ad54c121741941097c4206446a9fcb3c4ded6e356c8aba902c06e7781a20ed9` |
| Protected-files archive | `7c32b41f1e2715c87afe568e493484db36d76bcaeec6618cadef829d0df6f200` |
| Archive index | `b0895161d0ac8a87b48ad4c29a82bc89fc5025fe5ff19a9f6a4c994dbaec0cd5` |

Signed package 46990012307 remains unchanged and uninstalled. The single authorized Codespace host stop/start, post-install Gateway/service/mobile verification and later Arena integrations remain pending until the new comparison blocker is understood and admission succeeds.
