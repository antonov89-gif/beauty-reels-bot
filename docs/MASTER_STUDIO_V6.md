# MASTER STUDIO — GLOBAL SKILLS INTEGRATION V6.0

Переносимая AI-студия поверх исторического сериала про Людовика XIV
(`map_shorts/history_channel/`, ветка `claude/funny-bardeen-uj4fiv`).
Единый источник правил: `AGENTS.md`. Канон скиллов: `.agents/skills/`.

## Архитектура
- Роутер + lazy loading: `scripts/studio/router.py` + `SKILL_ROUTER.json` (макс. 4 скилла).
- GRAPH-FIRST память: `scripts/studio/graph.py` → `graph.json` (39 узлов, секреты исключены).
- Пайплайн из 23 гейтов: `scripts/studio/pipeline.py` + `SESSION_STATE.json`.
- Self-improvement: `scripts/studio/self_improve.py` (CREATE→…→LEARN, макс. 3 цикла).
- Проверки: `lipsync_check.py` (SRT), `color_check.py` (PPM + COLOR_LOCK).
- Память: GLOBAL_MEMORY + LEARNED_RULES + ERROR_REGISTRY + QUALITY_HISTORY + локи
  (STYLE/BRAND/FACE/VOICE/COLOR).
- Агенты цикла: orchestrator/producer/inspector/critic/improver/learning-agent.
- MCP: playwright, context7, firecrawl (ключ только через env).

## Что добавлено / адаптировано / протестировано
- Добавлено: AGENTS.md, 6 реестров, 14 файлов памяти/локов, 16 скиллов, 6 агентов,
  10 скриптов студии, 17 тестов, 5 документов docs/, .mcp.json, graph.json.
- Адаптировано: Graphify (Apache-2.0), Context Engineering (MIT), Spec Kit SDD (MIT).
- Документировано без установки: RTK, context-mode, Three.js/Blender, HyperFrames/Remotion,
  Whisper/SyncNet, платные генерации и публикация (все gated).
- Протестировано: 17/17 unittest PASS + реальный EP1_ru.srt (42 реплики, 127 с, PASS).
- Отсутствует/не работает в Arena: ffmpeg, pytest, Pillow, GPU, YouTube/IG-сеть, MCP-запуск.
  См. docs/CAPABILITY_LIMITS.md.

## Как продолжить
См. docs/SETUP_NEW_SESSION.md. Следующий шаг: владелец решает, мержить ли студийный
слой в ветку короля; затем rebuild graph на объединённом дереве + тестовая сцена
(генерация только после yes владельца).
