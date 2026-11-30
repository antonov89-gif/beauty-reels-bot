# TOOL INTEGRATION V8.2 — шесть инструментов в Kimi-базу

Дата: 2026-11-30 · Ветка Arena: `arena/756cdc9f-beauty-reels-bot` · Цель: `youtube-content-factory@main` (Kimi)
Реестр первоисточников: **`TOOL_INTEGRATION.json`** · Отчёт проверки: `INTEGRATION_REPORT.json` ·
Совместный прогон: `SYSTEM_CHECK.json` · Восстановление: `COMPONENT_MANIFEST.json` + `RECOVERY_REPORT.json`

Принцип: **оригинальные реализации, никаких имитаций, никаких переустановок работающего.**
Доступ к `youtube-content-factory` из Arena — **403** (чтение и запись), поэтому интеграция
поставляется через пакет `transfer/` (см. `docs/KIMI_BASE_TRANSFER.md`), а не прямым push.

---

## 1. Что проверено по каждому инструменту

| Инструмент | Оригинал | Лицензия | Версия/пин | Зависимости | Действие | Статус |
|---|---|---|---|---|---|---|
| **Spec Kit** | github/spec-kit · PyPI `specify-cli` | MIT | **1.4.5 = latest = установлена** | Python ≥3.11 (локально 3.11.2) | **не переустанавливался** | INSTALLED AND TESTED (`specify init` создаёт `.specify/`) |
| **Graphify** | Graphify-Labs/graphify · PyPI `graphifyy` | Apache-2.0 | установлена **0.9.112**, latest 0.9.123 | 0.9.123 требует Python ≥3.11.5 → **не совместим** с 3.11.2 | не переустанавливался; апгрейд только на хосте с Python ≥3.11.5 | INSTALLED AND TESTED (CLI `graphify --help` OK, `graph.json` 39 узлов) |
| **Reverse Engineer Video** | dotslashsimran/simcraft `skills/video/reverse-engineer-video` | MIT | upstream HEAD `58224d1318` (2026-11-09) | python3+numpy; опц. OpenCV/Whisper/tesseract/FFmpeg | не переустанавливался (вендор уже был) | INSTALLED AND TESTED (`breakdown.json` на реальном видео) |
| **OpenMontage** | OpenMontageInc/OpenMontage | **AGPL-3.0** | пин `2e003e65fa99a0f329478a2c1cdcf26bc481933a` (2026-11-16) | Python 3.11, Node 22.23.4, FFmpeg **и ffprobe**, системные шрифты, requirements.txt (16 пакетов) | **оригинал загружен** `vendor/fetch-openmontage.sh` → `vendor/openmontage` (163 МБ, gitignored) | INSTALLED AND TESTED (upstream preflight + 1508 contract-тестов) |
| **Code Mode** | Cloudflare: npm `@cloudflare/codemode` **0.5.6** (MIT) + `cloudflare/mcp` (Apache-2.0) | MIT / Apache-2.0 | студийная реализация 8.2.0 | stdlib (subprocess, json) | доведена до оригинального паттерна | INSTALLED AND TESTED |
| **FreeLLMAPI** | tashfeenahmed/freellmapi | MIT | upstream HEAD `6a5705a844` (2026-11-29) | Node ≥20.18 <25, npm ≥10 (локально v22.22.3 / 10.9.8 → совместимо) | роутер готов, сервер не запускался | WRAPPER TESTED / **SERVER NOT VERIFIED** (127.0.0.1:3001 refused) |

### OpenMontage — фактические результаты оригинала (не адаптера)
- `tools.tool_registry.provider_menu()`: **27 capability**, **16 инструментов доступны без ключей**, 144 требуют ключей/установки; платных вызовов — 0.
- Собственный контракт-набор upstream `pytest tests/contracts/`: **1508 passed, 5 failed, 11 skipped за 26.6 s**.
- Все 5 падений — **средовые, не дефекты кода**: pygments (код-сниппеты на экране) требует системный шрифт;
  валидация локального аудио в seedance требует **ffprobe** (imageio-ffmpeg даёт только ffmpeg).
- `backlot` CLI работает: `python -m backlot --help` → `{open, serve}` (живой сториборд, fastapi+uvicorn).
- Структура: 2285 файлов · `.agents` 580 md-файлов скиллов/знаний · `tools` 222 модуля · `tests` 195 ·
  13 `pipeline_defs` · 22 модуля `lib`.
- **Мост к HyperFrames уже в upstream**: `lib/hyperframes_style_bridge.py` + `make hyperframes-doctor|warm`.
  Playbook YAML → CSS-переменные `:root` + `DESIGN.md` при `render_runtime=hyperframes`; схема плейбука
  **не форкается** → стиль Kimi HyperFrames остаётся авторитетным.
- `config.yaml` по умолчанию: `budget.mode=warn`, `total_usd=10.00`, `single_action_approval_usd=0.50`,
  `require_approval_for_new_paid_tool=true` — согласуется с правилом «спрашивать до каждого платного вызова».

### Code Mode — что взято из оригинала Cloudflare
`search()` + `execute()` вместо N отдельных инструментов; компактный типизированный API
(**18 инструментов ≈ 596 токенов**); промежуточные данные остаются в песочнице; результат ограничен
токен-бюджетом (по умолчанию 6000, как в upstream) и **остаётся валидным JSON**: списки сохраняют первые
элементы целиком, длинные строки обрезаются, каждый срез помечен `--- TRUNCATED ---`; песочница без сети,
таймаут 30 s; учётные данные в план не принимаются (`--api-key …` → BLOCKED), а в выводе затираются (`[REDACTED]`).
Замер на реальном payload (200 элементов): **99.0 % экономии токенов**, JSON остался валидным.

## 2. Слияние с уже установленным (без дублей)

| Существующий компонент | Как объединён |
|---|---|
| **RTK** (Apache-2.0, `dev-1.3.0-rc.701`) | Kimi-owned, verify-only; в Arena **BLOCKED** (загрузка релиза curl 35, cargo нет). Домен `token-economy` + запись в манифесте. |
| **Context Mode** 2.2.4 (Elastic-2.0) | установлен, `--version` проверен; работает вместе с Code Mode (капы вывода) и `context-engineering`. |
| **Memory Engine** (Kimi `scripts/memory_engine.py`, `context_mode_store.py`) | репозиторий 403 → **NOT VERIFIED**; `scripts/studio/memory_unified.py` держит тот же интерфейс (global/channels/projects, MEMORY/DECISIONS/LESSONS/STYLE_LOCK, ASSETS+SHA-256). Чужие ключи `ASSETS.json` сохраняются, чужие записи не перезаписываются. |
| **HyperFrames** (Kimi) | 403 → NOT VERIFIED; точка слияния — upstream-мост OpenMontage (`hyperframes_style_bridge`, `make hyperframes-doctor`). |
| **Self-Improvement Engine** | свой `self_improve.py` усилен: исправление **внутри первого цикла**, сила фикса пропорциональна измеренному дефекту, откат при падении счёта. Аналоги upstream для сверки на factory: `lib/variation_checker.py`, `lib/scoring.py`, `lib/slideshow_risk.py`. |
| **33 скилла короля + 20 скиллов Arena** | `SKILL_UNION.json`: **16 функциональных доменов, 53 уникальных скилла**, `uncovered=[]`; скиллы чужой базы определяются как `foreign_base_skills` и сохраняются нетронутыми. |
| **Скиллы Kimi (997 файлов upstream OpenMontage + factory)** | не дублируются в наш реестр: OpenMontage-скиллы остаются в его дереве, factory-скиллы — в factory; наш слой ссылается на них через домены union'а. |

## 3. Автоактивация по задаче (все новые сессии)

- `AUTOACTIVATE.json` — **17 триггеров**; `session_start` = always; `pre_publish → authenticity-check` = mandatory.
- Новые триггеры V8.2: `production_engine` (openmontage/montage/backlot/playbook/pipeline/hyperframes…),
  `tool_integration` (spec-kit/graphify/simcraft/freellmapi/code mode/версии/лицензии…),
  `system_check` (совместный прогон), расширенный `recovery`.
- `SESSION_START.md` + `.claude/hooks/session_start.py` (SessionStart-hook добавляется union-merge'ем:
  permissions/plugins/marketplaces/PreToolUse/auth не меняются, идемпотентно, с бэкапом).
- Lazy loading: подгружаются только SKILL.md активированных скиллов; `code_mode.search()` отдаёт
  компактный API инструментов вместо полных схем.

Проверено: «собери montage через OpenMontage playbook» → `production_engine` + `video_production`;
«проверь версии и лицензии инструментов» → `tool_integration` + `recovery`; «привет» → ничего (ложных активаций нет).

## 4. Совместный практический тест всей системы

`python3 scripts/studio/system_check.py --brief` — 12 этапов на **реальном медиа** (FFmpeg-рендер
дефектного клипа: пересвет + тихий звук), платных вызовов 0:

| Этап | Результат |
|---|---|
| 1 make_clip · 2 probe · 3 reverse_engineer (Simcraft) · 4 color_check · 5 subtitle_check | PASS |
| 6 self_improve | **PASS** — score 75 → 100, «cleared in 1 cycle» |
| 6a negative_control (битый SRT) | PASS — движок честно сказал FAIL «1 critical defects remain (blocks PASS)» |
| 6b quality_preserved | **PASS** — блики 14.1 % → 0.0 %, счёт 75 → 100, фикс не ухудшил картинку |
| 7 lipsync | **NOT VERIFIED** (веса Whisper недоступны: huggingface TLS) |
| 8 openmontage_preflight · 8b bridge | PASS (27 capability; мост HyperFrames найден) |
| 9 freellmapi_health | **NOT VERIFIED** (сервер не запущен; connection refused) |
| 10 assets_verify · 11 graph_build | PASS (SHA-256; Graphify 39 узлов) |
| 12 code_mode_budget | PASS — 2201 → 1316 токенов (**40.2 % экономии**), JSON остался валидным |

Итог: **13 PASS / 2 NOT VERIFIED / 0 FAIL**. Юнит-тесты: **76/76 PASS**.

### Прогон пакета на симулированной Kimi-базе (маршрут bootstrap, codeload)
Стенд с `scripts/memory_engine.py`, чужим `ASSETS.json` (version=kimi, index, чужой SHA), собственным
`.gitignore` (`pipeline/`, `*.log`), `settings.json` короля, `.mcp.json`, байтами видео, скиллом `hyperframes`:
- `apply.sh` rc=0 · **71 тест OK (5 skipped** — upstream-тесты OpenMontage честно пропущены, дерева нет) · удалений 0
- `verify.sh`: **19 PASS / 0 FAIL**
- `integration.py`: 9/12 present, **0 переустановок**; OpenMontage → «not fetched» (честно, без имитации)
- system_check на стенде: PASS, качество 75 → 100, блики 14.1 % → 0.0 %, экономия 2190 → 1346 токенов (38.5 %)
- Kimi intact: `AGENTS.md`, байты видео, `ASSETS` version/index/чужой SHA, permissions=7, plugins=2,
  PreToolUse=1, `.mcp.json`, `memory_engine.py`, `hyperframes` (определён как `foreign_base_skills`)
- после копирования оригинала OpenMontage в стенд: `integration.py` → **10/12 present**, preflight PASS,
  `commit_matches_pin=true`, дерево AGPL игнорируется git (0 файлов в статусе)

## 5. Экономия токенов и исключение повторной работы

- Code Mode: компактный API ≈ 596 токенов вместо N схем; бюджеты на результат; 99 % экономии на больших
  payload; промежуточные данные не попадают в контекст.
- `ASSETS.json` + `ASSETS.arena.json`: SHA-256 студийных артефактов → дрейф **обнаруживается**
  (в этой сессии поймано 5 изменённых файлов), а не пересчитывается заново.
- Recovery без переустановки: порядок repo-файлы → vendor → кэш → патч → **fetch-скрипт upstream** →
  pin-установка (только `--allow-install`); Kimi-owned никогда не переустанавливается; auth — `never_touch`.
- Детерминированные отчёты (`AUTOACTIVATE.json`, `RECOVERY_REPORT.json`, `INTEGRATION_REPORT.json`)
  не содержат таймстемпов → прогон тестов не «пачкает» дерево и не плодит повторные коммиты.
- `SKILL_UNION.json`: одна реализация на функцию, 11 доменов сообщают о слитых дублях.

## 6. Сохранено в GitHub (исходники, конфиги, версии, инструкции восстановления)

- `TOOL_INTEGRATION.json` — первоисточники, пин-версии/коммиты, лицензии, зависимости, доказательства, команды установки.
- `COMPONENT_MANIFEST.json` (15 компонентов) + `scripts/studio/recover.py` + `RECOVERY_REPORT.json`.
- `vendor/fetch-openmontage.sh` — загрузка **оригинала** на пин-коммите (никогда поверх существующего дерева).
- `.agents/skills/reverse-video/vendor/simcraft/` — вендор MIT + `UPSTREAM.md` + `ARENA_PATCH.diff`
  (наша единственная правка сохранена как повторно применяемый дифф; 7/8 скриптов байт-в-байт как upstream).
- `transfer/arena-additive.patch` + `apply.sh` + `verify.sh` + `king-export/` (33 скилла короля дословно).
- `INTEGRATION_REPORT.json`, `SYSTEM_CHECK.json`, `docs/TOOL_INTEGRATION_V8.md`, `AGENTS.md` §V8.2.
- Само дерево OpenMontage (163 МБ, AGPL) в git **не коммитится** — только пин + fetch-скрипт.

## 6b. Дефекты, найденные и исправленные при интеграции (V8.2)

| # | Дефект | Исправление | Доказательство |
|---|---|---|---|
| 13 | `.gitignore` не поддерживал inline-комментарии: строки вида `vendor/*/  # …` были **нерабочими шаблонами** → дерево AGPL, бэкапы и логи могли попасть в коммит | `scripts/studio/ignore_rules.py`: пояснения на отдельных строках, один самоуправляемый блок, refresh вместо накопления | реальный `git check-ignore`: `vendor/openmontage/`, `.arena-backup/`, `*.bak-*`, `model_usage.jsonl` → IGNORED; `vendor/fetch-openmontage.sh`, simcraft, `transfer/` → остаются в git |
| 14 | На чужой базе (factory со своим `.gitignore`) наши правила отсутствовали entirely | append-only guard в `apply.sh` (до и после патча) + `verify.sh` проверки; чужие строки сохраняются, пишется бэкап, повторный запуск — no-op | симуляция: factory `.gitignore` c `pipeline/`, `*.log` сохранён, правила добавлены, `check` PASS |
| 15 | `stage()` в system_check присваивал PASS по умолчанию → **ложный PASS** для `model_router.health` (сервер недоступен) | вердикт обязателен; иначе `UNKNOWN` + причина; health маппится явно | тест `test_stage_never_defaults_to_pass`; в отчёте `9_freellmapi_health = NOT VERIFIED` |
| 16 | `self_improve.run(cycles=1)` только диагностировал и никогда не чинил | фикс выполняется внутри каждого цикла, сила пропорциональна измерению | белый клип: блики 100 % → 0 %, счёт 25 → 100, `improved=true` |
| 17 | `_worst()` читал `report["frames"]` (счётчик) как список → `TypeError` при фиксе | чтение измерений из `report["color"]["frames"]` + защита типов | 5 сценариев: clean/white/overexposed/broken-SRT/no-audio |
| 18 | Отчёты с таймстемпами «пачкали» дерево при каждом прогоне тестов | детерминированные `INTEGRATION_REPORT.json` / `RECOVERY_REPORT.json` / `AUTOACTIVATE.json` | 3 последовательных прогона: `git status` чист |
| 19 | `code_mode` не принимал абсолютный путь интерпретатора (`/usr/bin/python3` → BLOCKED) | allowlist проверяет basename пути | тест `test_execute_truncates_json_output_structurally` |
| 20 | `recover.py` предлагал **неверный маршрут восстановления**: для внешних компонентов (rtk, freellmapi-server) шаг «transfer-патч» срабатывал раньше fetch-скрипта → инструкция `git apply --3way docs/studio-v7.patch`, которая не может восстановить бинарник/сервис | `is_external()`: kind ∈ {binary, service, git-clone, docker, upstream} или owner `external-upstream` или есть `fetch` → патч не предлагается, сначала fetch-скрипт | `recover.py --restore --only rtk` → `FETCH_AVAILABLE`, manual `bash vendor/fetch-rtk.sh`; тест `test_external_component_is_not_pointed_at_a_repo_patch` |
| 21 | Поле `fetch` в манифесте писали в двух форматах (`vendor/fetch-openmontage.sh` и `bash vendor/fetch-rtk.sh`); `ROOT / fetch` для второго никогда не существовал → шаг 4 молча пропускался | `fetch_script()` нормализует оба формата (снимает `bash`/`sh`/`./`) | тест `test_fetch_field_is_normalized_from_both_forms`; 4 компонента → все скрипты существуют |
| 22 | `install` как **строка** (upstream-однострочник `curl … \| sh`) попадал в `subprocess` как argv и в `" ".join(...)` → вывод «c u r l - f s S L …» (склейка по буквам) | `install_cmd()`: строка = документированная команда (не исполняется вслепую), список = argv; добавлено `install_upstream` | тест `test_install_string_is_never_argv_and_never_char_joined`; `--allow-install --only rtk` → `FETCHED_BUT_NOT_VERIFIED` + `why_not_verified: verify \`rtk gain\` still fails: not found: rtk` |
| 23 | Список файлов постоянной памяти в `memory_unified.py register-all` был **захардкожен** → новые контроллеры не попадали в индекс (дрейф) | `default_paths()`: все `scripts/studio/*.py` + реестры, выводимо, `--paths` переопределяет | 13 → **39** зарегистрированных активов; `verify-assets --strict` PASS; реестр сам поймал правку `system_check.py` (MISMATCH) до повторной регистрации |
| 24 | `freellmapi_ctl.doctor()` возвращал **статический** список «что здесь работает» (адаптер проверен, 548 пакетов, upstream-тесты) — то есть утверждал работу, которой в текущем окружении не было | список собирается из реальных проверок: адаптер `node-sqlite.ts` действительно исполняется (tsx, CREATE/INSERT/SELECT), число пакетов читается из `node_modules`, состояние `.env`/сервера — из замеров | две разные базы: arena → 575 пакетов, симуляция → 548; тест `test_doctor_claims_are_measured_not_static` |
| 25 | Зонд адаптера писал временный файл **внутрь** `vendor/freellmapi` (изменение оригинального дерева) | зонд создаётся во временном каталоге, импорт по абсолютному пути | тест `test_probe_never_writes_into_the_upstream_tree` (снимок каталога до/после) |
| 26 | На свежей базе (без `node_modules`) doctor ставил диагноз «prebuild-install: загрузка заблокирована», хотя до загрузки дело не доходило; при отсутствующем каталоге пакета `_run` падал в `FileNotFoundError` | отдельные ветки: «зависимости не установлены» → `bash vendor/fetch-freellmapi.sh`; «npm удалил пакет после падения сборочного скрипта»; иначе — цитата реального вывода, а не типовая фраза | тест `test_doctor_separates_missing_deps_from_blocked_native_build`; в симуляции: «better-sqlite3 is not in node_modules at all» |
| 27 | `status()` падал с `ValueError`, если дерево лежало вне репозитория (`TREE.relative_to(ROOT)`) | `_rel()`: относительный путь, когда возможно, иначе абсолютный | тот же тест (doctor на временном каталоге) |
| 28 | Два теста были привязаны к базе Arena: `.mcp.json` ожидал ключ в `env` (у Kimi — `${FIRECRAWL_API_KEY}` внутри URL) и `freellmapi-source` ожидался present (дерево gitignored, на перенесённую базу не попадает) | инварианты вместо конкретики: «ключ = `${VAR}`-плейсхолдер в любой форме», «present → NONE, absent → реальный маршрут, никогда не repo-патч» | симуляция factory: 90 тестов OK (skipped=7), verify 28/28 |

## 7. Ограничения соблюдены

Новый репозиторий не создан · файлы не удалены · авторизации не изменены · платные кредиты не расходовались (0) ·
существующая студия не пересоздавалась (Kimi-слой остаётся авторитетным, union сохраняет чужие скиллы) ·
имитаций нет (каждый инструмент — оригинал; отсутствующее помечено NOT INSTALLED / NOT VERIFIED / BLOCKED) ·
секреты не печатались и не коммитились · история не переписана, force-push не применялся.

## 9. Второй круг проверки: реальные установки и их пределы (2026-11-30)

Всё ниже выполнено **на самом деле**, а не по документации. Платных расходов: 0.

### 9.1 OpenCode + официальная доставка скиллов — PASS
* `npm install -g opencode-ai@1.19.6` (MIT) → `/usr/local/bin/opencode`, `opencode --version` → **1.19.6**.
* Официальный CLI скиллов: `npx --yes skills@1.9.1 add dotslashsimran/simcraft --skill reverse-engineer-video -g -a opencode -y`
  → `~/.agents/skills/reverse-engineer-video`; `skills ls -g` показывает `Agents: OpenCode  Source: dotslashsimran/simcraft`.
  Без `-y` команда блокируется на интерактивном «Proceed?» — в неинтерактивной среде флаг обязателен.
* **Происхождение сверено побайтово**: установленный `scripts/analyze.py` идентичен upstream-блобу `58224d1318`,
  наша дельта точно равна `vendor/.../ARENA_PATCH.diff`; 10 файлов идентичны вендорной копии, единственное прочее
  отличие — upstream-`.gitignore` (`.venv/`, `__pycache__/`), которого нет в вендорном снимке.
* Контроллер: `python3 scripts/studio/opencode_skills.py status | list | ensure | drift`;
  `ensure` для уже установленного скилла возвращает `action: NONE — already installed — not re-installed`.

### 9.2 FreeLLMAPI (MIT) — оригинал установлен и реально запущен; сервер NOT VERIFIED
* `git clone https://github.com/tashfeenahmed/freellmapi` → `vendor/freellmapi`, HEAD **6a5705a**, LICENSE = MIT,
  `@freellmapi/server 0.2.1`, workspaces `shared, server, client, cli`, engines `node >=20.18.0 <25.0.0` (локально v22.22.3 → совместимо).
* `npm install` → **548 пакетов**, rc=0. Локальный `.env` с сгенерированным 64-hex `ENCRYPTION_KEY`, права 0600,
  файл в gitignore, значение **никогда не печатается** (контроллер дополнительно скрабит вывод регуляркой).
* Реально исполнен код оригинала: upstream-адаптер `server/src/db/node-sqlite.ts` через tsx →
  `UPSTREAM node:sqlite adapter OK -> {"name":"freellmapi-node-sqlite"}`; upstream-тест
  `src/__tests__/db/node-sqlite.test.ts` → **4 passed / 26 skipped**.
* Реальная попытка запуска сервера: `npm run dev -w server` → проверка `.env` прошла, затем
  `[server] Failed to start: better-sqlite3 is not installed. Reinstall dependencies, or use Node.js 22.13+ on Android/Termux.`
* **Причина доказана, а не предположена**: `npm install better-sqlite3@12.10.0` → `npm error code 1` в
  `prebuild-install || node-gyp rebuild --release`; `prebuild-install` печатает `unable to verify the first certificate`
  (хост готовых бинарников недоступен), `node-gyp` требует заголовки Node с nodejs.org (недоступен).
  `require('better-sqlite3')` при этом **проходит** (JS-обёртка грузится), но скомпилированных bindings нет →
  проверка в контроллере функциональная (`new Database(':memory:')` + insert/select), а не «по require».
* Следствие честно записано: 16 upstream-тестов fallback-логики импортируют тот же модуль →
  прогон здесь: 4 passed / 16 failed / 26 skipped, `MODULE_NOT_FOUND`.
* Восстановление на обычном хосте: `cd vendor/freellmapi && npm install && npm run dev -w server`
  (или `docker compose up -d` по upstream `docs/en/install/01-install.md`), затем
  `python3 scripts/studio/model_router.py health` должен показать `available=true`.
* Контроллер: `python3 scripts/studio/freellmapi_ctl.py status | doctor | start-hint`
  (`doctor` → `BLOCKED` + точная причина + что здесь всё же работает). **Никакой имитации FreeLLMAPI не создано.**

### 9.3 RTK (Apache-2.0) — исходники и лицензии в GitHub, бинарник NOT VERIFIED
* Исходник клонируется: `vendor/rtk` (`bash vendor/fetch-rtk.sh`), HEAD `1c6fe07`, `Cargo.toml`: **rtk 0.49.0**,
  edition 2024, `rust-version 1.91`, license **Apache-2.0**; INSTALL.md оригинала сохранён дословно как
  `vendor/RTK_UPSTREAM_INSTALL.md` (410 строк) с указанием происхождения.
* Проверка подлинности по upstream: **`rtk gain`**, а не `rtk --version` — одноимённый Rust Type Kit
  (crates.io; в PyPI — Ryanteck LTD) отвечает на `--version`. Верификация компонента в манифесте исправлена на `rtk gain`.
* Бинарник здесь не ставится: `install.sh` качает с `github.com/<repo>/releases/download/...`, что редиректит на
  `release-assets.githubusercontent.com` (не разрешён → `gh api` ассета вернул 0 байт, curl exit 35);
  маршрут из исходников требует cargo/rustc (отсутствуют). Статус — **NOT VERIFIED**, никогда не PASS.

### 9.4 Состояние после второго круга
* `integration.py` → **PARTIAL 9/13** (добавлен opencode как компонент), `reinstalls_performed: 0`,
  freellmapi помечен `SOURCE INSTALLED — SERVICE BLOCKED (native dep; see blockers)` — не «INSTALL REQUIRED».
* `recover.py --report` → missing: `rtk`, `freellmapi-server`; `freellmapi-source` и `opencode` — present, rc=0.
* `COMPONENT_MANIFEST.json` → **16 компонентов**; `memory_unified.py register-all` → **39 активов**, `verify-assets --strict` PASS.
* Тесты: **90/90 OK** (добавлены 14: контроллеры оригиналов, маршруты восстановления, нормализация `fetch`/`install`,
  измеряемые утверждения doctor, неизменность оригинального дерева).
* Совместный прогон `system_check.py`: **PASS 13 / 2 NOT VERIFIED** (lipsync — веса Whisper; freellmapi_health — native-драйвер),
  FAIL 0, token economy **3124 → 1316 (57.9 %)**, JSON остаётся валидным, `paid_spend: 0`.
* `transfer/verify.sh`: **28 проверок, 28 PASS / 0 FAIL** (добавлены: честность контроллера FreeLLMAPI, `.env` никогда
  не в git, маршрут OpenCode-скиллов, внешние компоненты в recovery, строковый `install` не argv, выводимый индекс памяти).

### 9.5 Финальная симуляция factory-базы (маршрут bootstrap/codeload, `/tmp/ffin4`)

База — чужой Kimi-репозиторий: свой `.gitignore` (`pipeline/`, `*.log`, `node_modules/`), king `.claude/settings.json`
(7 permissions, 2 plugins, PreToolUse-хук), `.mcp.json` с `${FIRECRAWL_API_KEY}` **внутри URL**, `scripts/memory_engine.py`,
скилл `hyperframes-2d`, видеофайл, `ASSETS.json` версии 7.4.0 с чужой записью.

| Проверка | Результат |
|---|---|
| `bash transfer/bootstrap-in-factory.sh unified-content-factory-v8` | rc=0; скачан запушенный пакет, `apply.sh` прошёл все шаги |
| Чужие пути сохранены | **53 пути** оставлены в версии factory (Kimi-база выигрывает конфликты) |
| `bash transfer/verify.sh` | **28 PASS / 0 FAIL** |
| Тесты на чужой базе | **90 OK (skipped=7)** |
| Удаления | **0** (`git status` не содержит `^ D`) |
| `.claude/settings.json` | permissions/plugins/PreToolUse **байт-в-байт**; добавлен только SessionStart-хук (автоактивация), бэкап `.bak-*` в gitignore |
| `.mcp.json`, `memory_engine.py`, видео, `ASSETS.json` (7.4.0, чужая запись `deadbeef…`), `knowledge.md`, чужой `.gitignore` | **без изменений** (sha256 совпал) |
| `integration.py` до загрузки оригиналов → после | 10/13 → **11/13**, `reinstalls_performed: 0` |
| `bash vendor/fetch-freellmapi.sh` на свежей базе | clone pin 6a5705a, `npm install` → **776 пакетов за 12 с**, `.env` 0600 создан, ключ не напечатан |
| `bash vendor/fetch-rtk.sh` | исходник + `rtk 0.49.0 / Apache-2.0 / rust-version 1.91`; бинарник — NOT VERIFIED |
| OpenMontage (AGPL) | адаптер PASS, pin-match true, 13 pipelines; preflight PASS: 27 capabilities / 16 key-free / **0 paid** |
| Деревья upstream и `.env` в git | **невидимы** (0 записей в `git status`, `git check-ignore` → IGNORED для всех трёх) |
| `freellmapi_ctl.py doctor` на второй базе | замер на месте: 548 пакетов (не 575), адаптер исполнен (`{"a":7,"b":"arena"}`), причина блокера — «better-sqlite3 is not in node_modules at all» |
| `opencode_skills.py drift` | 10/12 файлов идентичны вендорной копии; отличаются `scripts/analyze.py` (= ARENA_PATCH.diff) и upstream `.gitignore` |

## 8. Что сделать на factory-хосте (закроет оставшиеся NOT VERIFIED)

```bash
cd youtube-content-factory
bash transfer/bootstrap-in-factory.sh unified-content-factory-v8   # перенос слоя Arena+king
bash transfer/verify.sh                                            # 28 проверок (0 FAIL = можно коммитить)
python3 scripts/studio/integration.py                              # 6 инструментов + Kimi-компоненты (13)
python3 scripts/studio/recover.py --report                         # RTK / Memory Engine / HyperFrames / OpenCode
bash vendor/fetch-openmontage.sh                                   # оригинал OpenMontage, AGPL, pin 2e003e65 (если ещё нет)
sudo apt install -y ffmpeg fonts-dejavu                            # ffprobe + шрифты закроют 5 падений upstream-тестов

# FreeLLMAPI (оригинал, MIT): исходники + зависимости + локальный .env, затем сервер
bash vendor/fetch-freellmapi.sh                                    # clone pin 6a5705a, npm install, .env (0600)
cd vendor/freellmapi && npm install && npm run dev -w server       # native better-sqlite3 соберётся на обычном хосте
cd - && python3 scripts/studio/freellmapi_ctl.py doctor            # PASS = сервер поднялся; BLOCKED = причина указана
python3 scripts/studio/model_router.py health                      # должно быть available=true

# RTK (оригинал, Apache-2.0): проверка подлинности — `rtk gain`, НЕ `rtk --version`
bash vendor/fetch-rtk.sh                                           # исходники + версии/лицензия; не переустанавливает
curl -fsSL https://raw.githubusercontent.com/rtk-ai/rtk/master/install.sh | sh   # или cargo install --git …/rtk rtk
rtk gain                                                           # обязателен успешный вывод — иначе это чужой rtk

python3 scripts/studio/opencode_skills.py status                   # OpenCode + официальная доставка скиллов
python3 scripts/studio/system_check.py --brief                     # совместный прогон на реальном медиа
python3 scripts/studio/memory_unified.py register-all              # ПОСЛЕДНИМ: обновить индексы постоянной памяти
```

Порядок важен: `register-all` и `system_check.py` запускаются последними, иначе реестр активов
справедливо покажет MISMATCH на только что изменённых файлах (это не дефект, а защита от дрейфа).
