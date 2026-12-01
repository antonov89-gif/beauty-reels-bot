# Диагностика зависаний OpenCode — локальный evidence report

Дата проверки: 2026-11-30. Это исследование GitHub upstream и checkout, не обследование живого Codespace.

## Вывод

**Первопричина именно текущего зависания пока не установлена.** В доступной среде нет бинарника/процесса OpenCode, слушателей портов 4096/3001, каталогов `~/.local/share/opencode` и `~/.config/opencode` или SQLite-файлов. Значит, нет ни SSE-следов, ни логов провайдера, ни метрик БД, по которым можно отличить зависший provider/tool от потерянного браузерного потока.

Подтверждено по исходникам upstream: в документированной в runbook версии `v1.19.6` уже есть защита от типичного Safari background/resume сбоя — PR #13973 (merged 2026-02-17) добавил антибуферизационные заголовки, heartbeat и повторное подключение/resync на visibility. Поэтому «Safari свернул приложение» — правдоподобный триггер, но не доказанная первопричина в текущем окружении. Далее по вероятности — зависший provider/tool или проблема общей SQLite-нагрузки; выбрать между ними без наблюдений нельзя.

## Что проверено локально

- `opencode` не найден в PATH, процесс с именем `opencode` не запущен.
- Портов 4096 (OpenCode) и 3001 (FreeLLMAPI) среди слушателей нет.
- OpenCode config/data dirs не существуют; в checkout нет SQLite DB.
- Никакие Codespace, модельные endpoint’ы, Kilo или FreeLLMAPI не вызывались.
- Runbook указывает OpenCode `1.19.6`, но это документация, а не измерение установленной версии в Codespace.
- `scripts/opencode-guardian.sh` проверяет JSON `/global/health`; здоровый health endpoint не означает, что SSE, конкретная задача, MCP или provider завершились. Скрипт не собирает телеметрию зависшей задачи. Не запускать его как диагностический тест: при неуспешной health-проверке он перезапустит сервер.

## Сопоставление с оригинальным upstream

На tag [`v1.19.6`](https://github.com/anomalyco/opencode/tree/v1.19.6):

- SSE handler для `/event` (`packages/server/src/handlers/event.ts`) отправляет heartbeat каждые 15 секунд; выставляет `Cache-Control: no-cache, no-transform`, `X-Accel-Buffering: no` и `X-Content-Type-Options: nosniff`.
- V2 event handler (`packages/opencode/src/server/routes/instance/httpapi/handlers/event.ts`) отправляет `server.heartbeat` каждые 10 секунд с теми же anti-buffering headers.
- `packages/core/src/database/database.ts` включает WAL, `synchronous=NORMAL`, `busy_timeout=5000`, `cache_size=-64000`, foreign keys и passive WAL checkpoint. Пятисекундный busy timeout ограничивает ожидание lock, но не гарантирует отсутствия `SQLITE_BUSY`, ошибок или роста БД.
- `packages/opencode/src/provider/provider.ts` оборачивает fetch тайм-аутами: default `headerTimeout=300000 ms`, default SSE `chunkTimeout=300000 ms`; общий `timeout` действует только если задан. Следовательно, ожидание headers или SSE chunk до пяти минут может быть конфигурационным поведением; повторные попытки могут увеличить wall time. Это сильная проверяемая гипотеза для Kilo/FreeLLMAPI, не доказательство их текущей конфигурации.
- `packages/opencode/src/session/retry.ts` задаёт 2-секундный стартовый backoff, экспоненциальный рост и максимум 5 retries. `packages/opencode/src/session/prompt.ts` содержит `cancel(sessionID)` и прокидывает abort signal к LLM/tool execution. Тайм-аут/abort должны быть видны как событие/состояние сессии, но фактическое поведение конкретного provider adapter нужно сверить по логам.

Из upstream-репозитория, актуальные issue-страницы:

- [#10721](https://github.com/anomalyco/opencode/issues/10721) — iOS Safari/Firefox после background/resume показывал устаревшую историю. Автор закрыл issue со ссылкой на [PR #13973](https://github.com/anomalyco/opencode/pull/13973), который добавил visibility reconnect и resync. Этот класс проблемы исправлялся, но прокси/туннель, другой клиент или старый/не тот бинарник всё ещё могут давать похожие симптомы.
- [#17769](https://github.com/anomalyco/opencode/issues/17769) — stale SSE после сна и состояние сессии. Issue закрыт автоматикой после отсутствия активности; считать его подтверждённым исправлением нельзя. Указанная там пара 30-секундного server heartbeat / 15-секундного client timeout относится к версии 1.2.26 и не совпадает с исходниками v1.19.6 выше.
- [#12453](https://github.com/anomalyco/opencode/issues/12453) — мобильный клиент мог показать «Failed to send prompt», хотя prompt дошёл и сессия продолжала выполняться; stream ответа оборвался. Важно отделять ошибку доставки/отрисовки от фактического состояния job.
- [#62319](https://github.com/anomalyco/opencode/issues/62319) — открыт: stalled provider endpoint и неочевидные retries/logging. В комментариях подтверждался bounded retry около 85 секунд для конкретного теста v2.2.5; это не устанавливает таймауты Kilo или FreeLLMAPI на другой версии.
- [#53433](https://github.com/anomalyco/opencode/issues/53433) — открыт: tool без deadline может оставить шаг в ожидании; авторы обсуждали различающиеся bounds для инструментов. Зависший MCP/tool нельзя диагностировать как provider timeout только по индикатору «working».
- [#52237](https://github.com/anomalyco/opencode/issues/52237) — открыт: remote MCP после сбоя может остаться failed до перезапуска service.
- [#56282](https://github.com/anomalyco/opencode/issues/56282) — открыт: `SQLITE_BUSY`/corruption при множестве процессов на общей/параллельной FS; среда автора отличается, поэтому это не доказательство проблемы текущего Codespace.
- [#53879](https://github.com/anomalyco/opencode/issues/53879) — открыт: конкурентная инициализация SQLite; релевантно только при совпадающем startup/lock trace.
- [#53442](https://github.com/anomalyco/opencode/issues/53442) — открыт: provider sockets могут зависнуть после смены адреса хоста. Не следует переносить этот диагноз на Codespace без смены IP и соответствующего socket evidence.
- [#64616](https://github.com/anomalyco/opencode/issues/64616) — открыт: renderer SSE зависал при живом backend. Это desktop issue, не прямое доказательство проблемы Safari/mobile.

Итого: upstream подтверждает все перечисленные классы отказа, но несколько относятся к разным версиям/клиентам и не могут быть склеены в один диагноз без данных именно этого сервера.

## Безопасный порядок подтверждения первопричины (на живом хосте, только после разрешения)

Не перезапускать сервер, не очищать сессии и не выполнять запросы к моделям до снятия первичного набора доказательств.

1. **Идентификация экземпляра.** Зафиксировать фактические `opencode --version`, PID/start time, launch command (секреты из аргументов/окружения не печатать), путь к БД и установленный клиент. Сверить версию с runbook; не полагаться на него.
2. **Состояние без вмешательства.** Одним timestamped snapshot записать `/global/health`, PID/CPU/RSS, open file descriptors, listeners и размеры `opencode.db`, `-wal`, `-shm`, logs. Не публиковать URLs с токенами, headers, prompt, SQL rows или provider credentials.
3. **Различить UI/SSE и вычисление.** Проверить, получил ли сервер prompt и создал ли user message. Сопоставить session status/последние события с браузерной вкладкой. Через отдельное read-only SSE подключение (к нужному endpoint именно установленной версии) зафиксировать время `server.connected`, heartbeat и reconnect; не посылать prompt. После resume Safari сравнить visibility/reconnect и снова загрузить состояние существующей сессии, не создавая новую.
   - Серверная сессия завершилась, но Safari не обновился → клиент/SSE/proxy/resync.
   - Сессия остаётся busy и нет assistant/tool completion → исследовать provider или tool/MCP.
4. **Провайдер без платного теста.** Использовать только уже существующие логи/метрики и безопасные metadata: provider id, request start, first-byte time, attempts, cancel/abort, final status. Не повторять генерацию и не звать модель для проверки. Сопоставить Kilo и FreeLLMAPI только по естественным запросам, если они уже были; иначе причины и стоимость не подтверждены.
5. **Инструмент/MCP.** Определить последний незавершённый tool call из status/error metadata; сверить с MCP process/connectivity и child PID. Не запускать повторный tool, не прерывать задачу до сохранения идентификатора и состояния. `session.interrupt` может менять задачу и потому требует отдельного согласия владельца.
6. **SQLite.** Сначала снять read-only метрики размера/mtime и process ownership. Проверять SQLite только на безопасной snapshot/backup, не на открытой live DB простым копированием. Зафиксировать `SQLITE_BUSY`/extended error, duration/lock wait, WAL size/checkpoint и число процессов, использующих один data dir. Не запускать `VACUUM`, `integrity_check` по live базе, checkpoint вручную или чистку сессий в ходе диагностики.
7. **Память/MCP нагрузка.** Снять RSS/CPU, число дочерних процессов, число MCP соединений и логи GC (если уже доступны); сравнить idle и период зависания. Нет таких измерений — утечка памяти остаётся гипотезой.
8. **Восстановление без restart.** После сохранения снимка проверить только восстановление существующего SSE подписчика/клиента и повторное чтение состояния сессии. Не запускать guardian и не перезапускать сервер. Успех восстановления подтверждать неизменным PID и тем же session ID; task ID/ответ не считать сохранённым, пока это не видно в session state.

В этой среде пункты 1–8 для реального сервера не выполнены: нет процесса/БД/сети Codespace. Этот документ не является утверждением, что текущая задача зависла из-за Safari, Kilo, FreeLLMAPI, SQLite или MCP.
