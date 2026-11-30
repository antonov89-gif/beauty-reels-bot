# Аудит ветки короля (claude/funny-bardeen-uj4fiv @ d292b1c, 2026-11-30)

Метод: `gh api` (trees/contents) — полный `git fetch` в Arena таймаутит (E001).

## Уже было (не трогали, не дублировали)
- `.claude/skills/` — 33 скилла: agent-reach, api-and-interface-design, authenticity-check,
  browser-testing-with-devtools, channel-style-dna, ci-cd-and-automation, cinematic-youtube,
  claude-automation-recommender, claude-youtube, code-review-and-quality, code-simplification,
  constraint-driven-development, context-engineering, debugging-and-error-recovery,
  deprecation-and-migration, documentation-and-adrs, doubt-driven-development,
  frontend-ui-engineering, git-workflow-and-versioning, idea-refine, incremental-implementation,
  observability-and-instrumentation, performance-optimization, planning-and-task-breakdown,
  security-and-hardening, shipping-and-launch, source-driven-development, spec-driven-development,
  test-driven-development, using-agent-skills, video-dna-analyzer, youtube-cinematic-dna,
  youtube-growth-engine.
- `.claude/agents/` — 6: character-card-specialist, clip-inspector, model-economist,
  pregen-reviewer, reference-comparator, viewer.
- `.claude/plugins/ecc/` — Everything Claude Code (всего .claude/ ≈ 1257 файлов).
- `.claude/hooks/require_preflight.py`, `.mcp.json` (playwright/context7/firecrawl), `CLAUDE.md`.
- `map_shorts/history_channel/` — louis_card 52, louis_ep1 441, louis_ep2 645, voice 91,
  louis_series_bible.md, quality_standard.md, tools/ (check_resolution, clip_qc, preflight,
  quality_metrics, ref_compare), REFERENCE_RULES.md, project.json, spend_ledger.md.
- Отсутствовало: `AGENTS.md`, `.agents/` — добавлено MASTER STUDIO V6.0 на arena-ветке.

## Официальные источники (проверены 2026-11-30 через GitHub API)
| Репозиторий | Лицензия | Stars | Push | Решение |
|---|---|---|---|---|
| Graphify-Labs/graphify | Apache-2.0 | 155 004 | 2026-11-28 | Реализован stdlib-аналог (graph.py), CLI не ставили |
| rtk-ai/rtk | Apache-2.0 | 88 221 | 2026-11-29 | Документирован, бинарь не ставили |
| mksglu/context-mode | NOASSERTION | 34 604 | 2026-11-29 | Не ставили (лицензия неясна) |
| muratcankoylan/Agent-Skills-for-Context-Engineering | MIT | 18 450 | 2026-11-27 | Адаптирован в context-engineering |
| github/spec-kit | MIT | 152 916 | 2026-11-26 | SDD-гейты адаптированы, CLI не ставили |

## Среда Arena (факт)
Python 3.11.2 (stdlib), Node 22.22.3, git 2.39.5. НЕТ: ffmpeg/ffprobe, pytest, Pillow, cv2, GPU.
Сеть: только github.com / api.github.com / registry.npmjs.org / pypi.org.
Вывод: студия — stdlib-only; медиа-проверки без ffmpeg = NOT VERIFIED (честно, не PASS).
