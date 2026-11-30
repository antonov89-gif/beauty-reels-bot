# Как продолжить в новой сессии (любой агент: Arena/Kimi/Codex/Claude/OpenCode)

1. Прочитай `AGENTS.md` (обязательные правила).
2. Запусти `python3 scripts/studio/bootstrap.py` — минимальный контекст.
3. Проверь граф: `python3 scripts/studio/graph.py query <keyword>` (GRAPH-FIRST).
   Если graph.json устарел: `python3 scripts/studio/graph.py build`.
4. Выбери скиллы: `python3 scripts/studio/router.py --task "<задача>"` — грузи ТОЛЬКО их.
5. Проверь гейт: `python3 scripts/studio/pipeline.py --state SESSION_STATE.json`.
6. Работай по скиллам; каждый гейт отмечай в SESSION_STATE.json (memory.py set-stage/set-next).
7. После значимых изменений: rebuild graph + обнови GLOBAL_MEMORY.md + QUALITY_HISTORY.json.
8. Тесты: `python3 -m unittest discover -s tests -v` (должны быть зелёными).
9. Полная настройка: `sh scripts/studio/setup.sh` (идемпотентна, без тяжёлых установок).

## Восстановление навыков
- Канонические скиллы: `.agents/skills/*/SKILL.md` (16 шт., lazy-loaded).
- Claude-адаптеры: `.claude/skills/*/SKILL.md` (указатели, без дублирования).
- Агенты: `.claude/agents/*.md` + `.agents/agents/*.md` (6 новых + 6 на ветке короля).
- Реестры: GLOBAL_SKILL_REGISTRY / TOOL / MCP / AGENT / SKILL_ROUTER / CAPABILITY_MATRIX.
- Память и локи: GLOBAL_MEMORY / SESSION_STATE / LEARNED_RULES / ERROR_REGISTRY /
  QUALITY_HISTORY / BEST_PRACTICES / FAILED_APPROACHES / REGRESSION_TESTS /
  STYLE_DNA / BRAND_LOCK / FACE_LOCK / VOICE_LOCK / COLOR_LOCK.
- MCP: `.mcp.json` (playwright, context7, firecrawl с ${FIRECRAWL_API_KEY}).
- Ветка короля: `claude/funny-bardeen-uj4fiv`, проект `map_shorts/history_channel/`.
  Медиа не копируются в arena-ветку — ссылки и пути в GLOBAL_MEMORY.md.
