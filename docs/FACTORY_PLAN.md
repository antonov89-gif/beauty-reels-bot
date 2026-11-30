# Factory Plan — единый репозиторий youtube-content-factory (план, не факт)

Целевой основной репозиторий управления студией: `antonov89-gif/youtube-content-factory`.
Текущее состояние: **BLOCKED (403)** — Arena не может читать/писать factory.
Данный файл — план переноса, а не заявление о выполненном слиянии.

## Целевая структура (после доступа)
- `youtube-content-factory/` — управление: AGENTS.md, реестры, .agents/skills (20), .claude/,
  scripts/studio/, memory/ (global/channels/projects), ASSETS.json, graph.json.
- `beauty-reels-bot/map_shorts/history_channel/` — король (оригинал, до безопасного переноса).
- `youtube-factory/vendor/freellmapi/` + `bin/start-freellmapi.sh` — FreeLLMAPI (если есть на factory).
- Spec Kit: `.specify/` (constitution/specify/clarify/plan/tasks/analyze/implement) для крупных изменений.

## Шаги
1. Доступ к factory → fetch af27ac4.
2. Diff Kimi memory_engine ↔ memory_unified; объединить без конкурирующих систем памяти.
3. Перенос студийного слоя (studio-v7.patch + V8 файлы) поверх factory.
4. Graphify rebuild + ASSETS verify + 35 тестов.
5. FreeLLMAPI up → router READY → Code Mode в проде.
