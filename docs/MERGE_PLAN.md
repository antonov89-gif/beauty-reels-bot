# Безопасный план переноса студийных изменений на ветку короля (V7.0)

## Факт расхождения (проверено gh compare 2026-11-30)
- `claude/funny-bardeen-uj4fiv...arena/756cdc9f-beauty-reels-bot`: **ahead=15, behind=1050, diverged**.
- King tip: `d292b1c`. Arena tip (V6): `c5f272c`. Слепое слияние запрещено.

## Почему нельзя мержить напрямую
- Arena-ветка основана на `main@d34cfce`, король — на 1050 коммитов поверх (map_shorts, .claude, stickman).
- Прямой merge даст конфликты и риск потери эпизодов/карточек/голоса. Media (сотни МБ) в arena-ветку не копировались — и не должны.

## Проверка конфликтов (по gh api, без fetch)
| Файл | King branch | Arena branch | Конфликт |
|---|---|---|---|
| AGENTS.md | отсутствует | новый (V6/V7) | НЕТ — только добавить |
| CLAUDE.md | есть (правила Mr. Buck + короля) | отсутствует | НЕТ — не трогать, AGENTS.md ссылается на него |
| .gitignore | есть | новый | ВОЗМОЖЕН — объединить вручную (king + studio) |
| .mcp.json | есть (3 сервера) | есть (та же тройка) | НЕТ — идентичен по смыслу, сверить diff |
| .claude/skills/ | 33 скилла | 14 адаптеров (новые имена) | НЕТ при новых именах; сверить пересечения |
| .claude/agents/ | 6 агентов | 6 новых (другие имена) | НЕТ |
| Память/реестры | отсутствуют | новые | НЕТ — только добавить |
| map_shorts/ | 1400+ файлов | отсутствует | НЕТ — не трогать |

## План переноса (выполняется владельцем / Codex на полном хосте)
1. На хосте с полным клоном: `git fetch origin claude/funny-bardeen-uj4fiv arena/756cdc9f-beauty-reels-bot`.
2. Создать ветку переноса от короля: `git checkout -b studio-v7-transfer origin/claude/funny-bardeen-uj4fiv`.
3. Применить студийный патч: `git apply studio-v7.patch` (сгенерирован из arena-ветки, только новые файлы).
4. Вручную объединить `.gitignore` (king + studio), сверить `.mcp.json`.
5. Проверить: `ls map_shorts/history_channel/louis_card louis_ep1 louis_ep2 voice` — всё на месте.
6. `python3 scripts/studio/graph.py build` на объединённом дереве; `python3 -m unittest discover -s tests -v`.
7. Коммит + PR на ветку короля. Force-push запрещён.

## Патч
`docs/studio-v7.patch` — полный diff студийных файлов (V6+V7) против базы `d34cfce`.
Применяется только поверх короля (шаг 3). Медиа не включены.
