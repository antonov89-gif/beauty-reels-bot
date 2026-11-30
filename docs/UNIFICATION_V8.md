# AI CONTENT FACTORY V8.0 — объединение (честный статус)

## Источники
| Источник | Статус в Arena |
|---|---|
| Kimi studio `youtube-content-factory@af27ac4` | **BLOCKED (403)** — приватный репозиторий, токен Arena не имеет доступа. Прямое слияние невозможно. |
| Король `beauty-reels-bot@claude/funny-bardeen-uj4fiv` | Доступен (публичный), аудит V6/V7. |
| Arena V7.0 `7fb527e` | Текущая ветка, 26 тестов PASS. |
| FreeLLMAPI (MIT, 60k★) | Код публичен; сервер 127.0.0.1:3001 **не запущен** (refused). Роутер готов. |
| Spec Kit (MIT) | **Установлен**: specify-cli 1.4.5, init протестирован. |
| Simcraft reverse-engineer-video (MIT) | **Вендорен** в `.agents/skills/reverse-video/vendor/simcraft/`, analyze PASS. |
| OpenCode | **NOT INSTALLED** (бинаря нет в Arena). |

## Что сделано в V8 (без доступа к Kimi)
- `model_router.py` — FreeLLMAPI-совместимый роутер (health/route/call, fallback, лимиты, логи токенов, защита от повторов). Сервер недоступен → NOT VERIFIED, не фейк.
- `code_mode.py` — настоящий песочный исполнитель (allowlist, таймауты, кап вывода, scrub секретов, измерение экономии контекста).
- `memory_unified.py` + `memory/` + `ASSETS.json` — тот же интерфейс, что Kimi Memory Engine (global/channels/projects, MEMORY/DECISIONS/LESSONS/STYLE_LOCK, SHA-256). Слияние с Kimi — механическое, когда доступ вернётся.
- `reverse_video.py` — обёртка Simcraft (FFMPEG env, breakdown.json/md, интеграция с DNA-скиллами).
- `spec_kit.py` — проверка/инициализация Spec Kit (constitution→implement).
- 4 новых скилла (итого 20), 9 новых тестов (итого 35 PASS).

## План объединения (когда будет доступ к factory)
1. Владелец открывает доступ Arena-токену к `youtube-content-factory` (или даёт ZIP/патч).
2. На полном хосте: fetch factory@af27ac4 + king + arena; diff `scripts/memory_engine.py` ↔ `memory_unified.py`.
3. Перенос: factory — основной репозиторий управления; король остаётся в beauty-reels-bot до безопасного переноса (MERGE_PLAN.md).
4. Rebuild graph (Graphify) на объединённом дереве; verify ASSETS SHA-256.
5. Запуск FreeLLMAPI (`bin/start-freellmapi.sh` на factory-хосте) → model_router health READY.

## Экономия контекста (реально)
Context Mode 2.2.4 (установлен), lazy loading + router, code_mode (измеренная экономия),
Strategic Compact (GLOBAL_MEMORY), Search First (graph query), Token Budget (router --budget),
Cost-Aware (model_router логи), Unified Memory, Continuous Learning (LEARNED_RULES).
RTK — BLOCKED (см. V7). Дубли не устанавливались.
