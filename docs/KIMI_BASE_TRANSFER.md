# UNIFIED CONTENT FACTORY V8.0 — KIMI BASE: аудит и перенос

Дата: 2026-11-30 · Ветка Arena: `arena/756cdc9f-beauty-reels-bot` · База: `youtube-content-factory@main` (Kimi)

Решение владельца: **основной репозиторий студии — Kimi `youtube-content-factory`**. Пересоздание
работающей системы запрещено. Arena дополняет её, ничего не заменяя.

---

## 1. Аудит фактической доступности (честно, без допущений)

| Источник | Доступ из Arena | Вывод |
|---|---|---|
| `antonov89-gif/youtube-content-factory` | **403** `Resource not accessible by integration`; `git ls-remote` → `Write access to repository not granted`; `gh search repos` → пусто | Приватный репозиторий, токен Arena не авторизован. **Ни один файл Kimi не прочитан.** Прямой push невозможен. |
| `beauty-reels-bot@arena/756cdc9f…` | Полный (публичный) | V6/V7/V8 слой Arena доступен, 45 тестов. |
| `beauty-reels-bot@claude/funny-bardeen-uj4fiv` | Полный через `gh api` | 33 скилла, 6 агентов, hook, settings.json выгружены дословно. |
| FreeLLMAPI (`tashfeenahmed/freellmapi`) | Код публичен (MIT, 60k★) | Сервер `127.0.0.1:3001` в Arena **не запущен** (connection refused). |
| Spec Kit (`github/spec-kit`) | Публичен | `specify-cli 1.4.5` установлен, `specify init` проверен. |
| Simcraft `reverse-engineer-video` | Публичен (MIT, 579★) | Завендорен, `analyze.py` проверен на реальном видео. |
| Graphify / RTK / Context Mode | Публичны | graphifyy 0.9.112 CLI OK; context-mode 2.2.4 OK; **RTK BLOCKED** (release-загрузка curl 35, cargo нет). |
| OpenCode | — | Бинарь отсутствует в Arena. |

**Следствие:** зависимости, установленные Kimi в его облачном окружении (RTK, HyperFrames, 2D/3D
библиотеки, Memory Engine, сервер FreeLLMAPI, OpenCode), **не объявляются перенесёнными**. Они
помечены `verify-only` в `COMPONENT_MANIFEST.json` и получат статус только после проверки внутри factory.

## 2. Механизм переноса (вместо прямого push)

Запись в factory недоступна → подготовлен **совместимый патч + безопасный аппликатор**: `transfer/`.

- `transfer/arena-additive.patch` — 135 файлов Arena (V6+V7+V8+V8.1). Аддитивный: пути, которые уже
  есть в factory, исключаются, **версия Kimi побеждает**.
- `transfer/apply.sh` — проверка identity репозитория → рабочая ветка → tar-бэкап в `.arena-backup/`
  → patch с excludes → установка 33 скиллов короля (copy-if-absent) → union-merge реестров
  → SessionStart hook (auth не трогается) → skill union → регистрация ассетов SHA-256 → recovery-отчёт
  → тесты → **guard удалений**. Никогда не коммитит, не пушит, не force-pushит.
- `transfer/verify.sh` — 15 проверок после применения.
- `transfer/bootstrap-in-factory.sh` — забирает пакет из публичной arena-ветки (codeload) и запускает apply.
- `transfer/MANIFEST.sha256` — контрольные суммы пакета (51 запись).

### Проверка механизма на симуляции Kimi-базы (реальный прогон)
Собран стенд `/tmp/factory-sim` с файлами в стиле Kimi (`scripts/memory_engine.py`,
`scripts/context_mode_store.py`, `ASSETS.json` c чужим ассетом и `index`, `memory/*.md`,
`.claude/settings.json` короля, `.agents/skills/hyperframes/`, копия king `authenticity-check`,
`.mcp.json`, байты видео, `vendor/freellmapi`, `bin/start-freellmapi.sh`) и прогнан настоящий `apply.sh`:

- apply rc=0 · **48/48 тестов OK** · guard удалений OK
- `verify.sh`: **15 PASS / 0 FAIL**
- Выжило всё Kimi-owned: `AGENTS.md` без изменений · `ASSETS.json` version=`kimi`, `index` сохранён,
  чужой SHA на месте · permissions=7 · plugins intact · PreToolUse=1 · `.mcp.json` без изменений ·
  `hyperframes`, `memory_engine.py`, байты видео intact
- Повторный запуск (идемпотентность): king skills installed=0 / skipped=33, SessionStart по-прежнему 1, удалений 0
- Skill union на чужой базе: `foreign_base_skills=["hyperframes"]`, `uncovered=[]` — Kimi-скилл определён
  как чужой и сохранён, а не помечен пропущенным
- Итоговая контрольная сборка: 139 файлов в патче, `verify.sh` 15/15, 0 удалений

### Прогон по маршруту bootstrap (реальная загрузка из публичной ветки)
`transfer/bootstrap-in-factory.sh` выполнен на чистом стенде без каталога `transfer/`: пакет
скачан с `codeload.github.com` (1016K), применён на ветке `unified-v8-final`:
- rc=0 · **48/48 тестов OK** · `verify.sh` **15 PASS / 0 FAIL** · удалений 0
- Kimi intact: `AGENTS.md`, байты видео, `ASSETS.json` (version=kimi, index, чужой SHA),
  permissions=7, plugins=2, PreToolUse=1, `.mcp.json` (playwright + vidIQ с `${VIDIQ_KEY}`)
- Два чужих скилла базы (`hyperframes`, `factory-3d`) определены как `foreign_base_skills` и сохранены

Это доказывает **механизм**, а не содержимое настоящего factory.

## 3. Исправленные ошибки (аудит GPT + находки симуляции)

| # | Ошибка | Исправление | Проверка |
|---|---|---|---|
| 1 | `code_mode` помечал план `FAIL`, когда шаг блокировался политикой безопасности | `verdict_of()` → отдельный вердикт `BLOCKED` | 3 сценария: PASS / BLOCKED / FAIL |
| 2 | `model_router.call` мог отправить запрос с пустым именем модели | guard: `NOT VERIFIED`, если `/v1/models` пуст | unit-тест |
| 3 | `memory_unified.add_asset` **терял чужие ключи** `ASSETS.json` (данные Kimi) | preserve всех top-level ключей + `foreign_keys_preserved` | тест на стенде Kimi |
| 4 | `verify_assets` валил весь реестр из-за чужого ассета | per-asset статус, `attention_foreign`, флаг `--strict` | 2 теста (default/strict) |
| 5 | Тест требовал V7-блок у **всех** скиллов `.agents/skills` → падение на Kimi-скиллах | Arena-owned определяются через `SKILL_UNION.json`, чужие не трогаются | прогон в симуляции |
| 6 | Два ложных PASS в манифесте: `freellmapi-server` и `mcp-authorizations` (verify возвращал 0 при недоступности) | verify-команды возвращают ненулевой код при реальной недоступности | recover --report: 9 present / 4 missing |
| 7 | Патч переноса не содержал новые скрипты V8.1 (генерировался из HEAD) | Генерация из staged-состояния, самопроверка `git apply --check` на пустом дереве | тест + прогон в симуляции |
| 8 | Вендорный Simcraft падал на `drawtext` (статический FFmpeg) | Листы опциональны, `breakdown.json/md` пишутся всегда; пропуск логируется честно | analyze PASS |
| 9 | Хеш-пиннинг **volatile** артефактов (`AUTOACTIVATE.json` с таймстемпом) давал ложный MISMATCH на чужой базе | Список `VOLATILE`: для них контракт — наличие, не содержимое | 2 теста: регенерация → PASS, реальный дрейф → FAIL |
| 10 | Относительные пути резолвились от CWD → `add_asset`/`verify_assets` ломались при запуске из другой директории | `resolve()`: относительные пути всегда от корня репозитория | прогон `verify-assets` из `/tmp` → PASS |
| 12 | Тесты были привязаны к базе Arena: требовали `firecrawl` в `.mcp.json` и писали в чужой `ASSETS.json` | MCP-тест проверяет инвариант (парсится + нет plaintext-ключей + `${VAR}`-плейсхолдеры) на любой базе; memory-тест изолирован в temp-root + отдельный read-only тест реестра | прогон bootstrap на стенде: 48/48 OK |
| 11 | Skill union считал скиллы чужой базы (Kimi `hyperframes`) «непокрытыми» → падение тестов на factory | Определение arena-authored по маркеру; чужие → `foreign_base_skills`, сохраняются как есть | тест на стенде + симуляция |

## 4. Механизм восстановления без полной переустановки

`COMPONENT_MANIFEST.json` (13 компонентов) + `scripts/studio/recover.py`:

- порядок восстановления: файлы репозитория → `vendor/` → локальный кэш → патч переноса → **pin-установка**
  (только с `--allow-install`, и никогда для компонентов с `do_not_reinstall_if_present`);
- Kimi-owned компоненты — **verify-only**: если компонента нет, статус `BLOCKED` + точная ручная команда
  для хоста, где он есть (RTK, HyperFrames, FreeLLMAPI-сервер, OpenCode);
- auth/MCP помечены `never_touch` → действие `SKIPPED` даже с `--allow-install`;
- ничто не объявляется восстановленным без фактического прохождения verify;
- отчёт: `RECOVERY_REPORT.json`. Текущий стенд Arena: **9 present / 4 missing** (rtk, freellmapi-server,
  opencode, hyperframes-2d-3d).

## 5. Автоактивация скиллов во всех новых сессиях

- `SKILL_UNION.json` — 14 функциональных доменов, **Arena 20 + king 33 = 51 уникальный скилл** (плюс чужие скиллы базы — отдельно, не перетираются),
  дубли объединены (`authenticity-check`, `context-engineering`), на функцию один canonical,
  `uncovered=[]`, `missing_paths=[]`. Kimi-скиллы зарезервированы как placeholders.
- `AUTOACTIVATE.json` — 14 триггеров (regex → скиллы), `session_start` = always,
  `pre_publish → authenticity-check` = mandatory.
- `SESSION_START.md` — генерируется на старте сессии: always-on скиллы, правда об окружении
  (recover), результат тестов, standing rules.
- `.claude/hooks/session_start.py` + `scripts/studio/merge_settings.py` — SessionStart-hook добавляется
  в `.claude/settings.json` union-merge'ем: permissions/plugins/marketplaces/PreToolUse/auth не меняются,
  идемпотентно, с бэкапом.
- Lazy loading: подгружается только SKILL.md активированных скиллов (экономия контекста).

## 6. Что сохранено / что не перенесено

**Сохранено (в пакете, дословно):** 33 скилла короля, 6 агентов короля, hook `require_preflight.py`,
настройки разрешений/плагинов (reference-копия), карточки и голос — через ссылки на king-ветку
(`map_shorts/history_channel/louis_card`, `voice/voice_lock.json`, `louis_series_bible.md`,
`quality_standard.md`, `spend_ledger.md`), весь слой Arena V6/V7/V8, накопленные знания
(`memory/`, реестры, locks, `graph.json`, `QUALITY_HISTORY`, `LEARNED_RULES`, `ERROR_REGISTRY`).

**Не перенесено (и не объявлено перенесённым):** содержимое самого factory (403) — Memory Engine,
HyperFrames, 2D/3D библиотеки, производственные шаблоны Kimi, рабочие MCP/авторизации Kimi,
исходные видео factory, RTK-бинарь, сервер FreeLLMAPI, OpenCode. Всё это проверяется и восстанавливается
**внутри** factory через `recover.py`; исходные видео и карточки короля остаются в `beauty-reels-bot`
до безопасного переноса (см. `docs/MERGE_PLAN.md`).

## 7. Следующие шаги

1. **Маршрут A (без доступа Arena):** на хосте с factory выполнить
   `bash transfer/bootstrap-in-factory.sh unified-content-factory-v8` → `bash transfer/verify.sh`
   → review `git status` / `git diff --stat` → commit → push ветки. Аппликатор не коммитит и не пушит сам.
   **Маршрут B:** выдать Arena-интеграции доступ к `youtube-content-factory`
   (Settings → Applications → Arena → Repository access) — тогда перенос выполню я в отдельной ветке.
2. Внутри factory: `python3 scripts/studio/recover.py --report` → закрыть BLOCKED-компоненты
   (RTK, HyperFrames, FreeLLMAPI, OpenCode) без переустановки.
3. `skill_union.py` заполнит kimi-placeholders реальными путями factory; `autoactivate.py --session-start`
   пересоберёт бриф сессии.
4. Graphify rebuild на объединённом дереве + `verify-assets --strict`.

## 8. Соблюдение ограничений

Новый репозиторий не создан · файлы не удалены (guard в apply.sh, 0 удалений в симуляции) ·
авторизации не изменены (`never_touch`, union-merge только SessionStart) · платные кредиты не расходовались
(0 за сессию) · работа в отдельной ветке · история не переписана, force-push не использовался ·
ключи не печатались и не коммитились (secret-scan в verify.sh) · непроверенное помечено NOT VERIFIED / BLOCKED.
