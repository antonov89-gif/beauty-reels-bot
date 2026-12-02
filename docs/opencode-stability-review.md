# Проверка устойчивости OpenCode в Codespace

Базовая ревизия — `e5a1feb797849995d5d53edaf26bec7258b762b0` (`chatgpt/opencode-public-gateway-review`). Для проверки на работающем Codespace использовался только режим `status` существующего workflow.

## HTTP 499 при чтении каталога команд

Запуск [№344](https://github.com/antonov89-gif/beauty-reels-bot/actions/runs/46914742007) дважды получил от OpenCode 1.19.6 на 4096 ответ 499 с пустым телом на `GET /command?directory=/home/codespace/youtube-factory`. Это заняло 4–9 мс. Локальный шлюз и внешний туннель передали тот же ответ с маркером upstream. В обоих раундах `/global/health` и `/session/status` отвечали 200, а в проверяемом каталоге не было сессий со статусом busy или retry.

В OpenCode 1.19.6 первый запрос инициализирует каталог команд в `InstanceState`; каталог включает MCP prompts и Skills. Effect 4.0.0-beta.83 исполняет первую загрузку в fiber запроса, запоминает его завершение и по умолчанию хранит результат без срока. HTTP-слой Effect помечает отмену соединения и отвечает 499. Если отмена приходится на первую загрузку, следующий запрос может получить из кэша ту же отмену. Изолированный тест с этой точной зависимостью воспроизводит последовательность `499, 499, 499` после единственного отключения клиента. Нулевой срок жизни для прерванной загрузки даёт `499, 200, 200`. Успешная вторая загрузка остаётся в кэше.

- В шлюзе завершённый запрос чтения `GET /command` без тела может дождаться локального OpenCode после отключения клиента. Предел ожидания заголовков остаётся 30 секунд. Одновременно допускается до 16 таких запросов.
- В [патче для OpenCode 1.19.6](../patches/opencode-v1.19.6-interrupted-instance-cache.patch) нулевой TTL применяется только к чистому прерыванию fiber. Собранный из тега `v1.19.6` бинарник прошёл прямую проверку `/command` после отмены первого запроса.
- Уже закэшированный 499 остаётся в памяти текущего процесса. Инвалидация проекта через API может затронуть исполняющиеся задачи. Такую операцию и замену бинарника в рамках проверки не выполняли.

Исходники [OpenCode](https://github.com/anomalyco/opencode/blob/v1.19.6/packages/opencode/src/effect/instance-state.ts), [ScopedCache](https://github.com/Effect-TS/effect-smol/blob/effect%404.0.0-beta.83/packages/effect/src/ScopedCache.ts) и [HTTP 499](https://github.com/Effect-TS/effect-smol/blob/effect%404.0.0-beta.83/packages/effect/src/unstable/http/HttpServerError.ts).

Отдельный сетевой тест запустил официальный OpenCode 1.19.6 с временным каталогом и локальной MCP-заглушкой. После отключения клиента штатный OpenCode дважды вернул 499 с пустым телом за 3 и 1 мс. Через исправленный шлюз повторный GET вернул 200, пока выполнялась реальная 12-секундная shell-команда. Прямой GET к тому же экземпляру тоже вернул 200, а команда завершилась без прерывания. Вызовы модели отсутствовали.

## SSE и повторы prompt_async

Шлюз обслуживает `/event` и `/global/event`. Он отправляет комментарий keep-alive между завершёнными событиями и закрывает upstream-поток после 90 секунд тишины. После обрыва клиент открывает новый GET. Шлюз передаёт `Last-Event-ID`, когда клиент его присылает. Для пропущенных событий состояние восстанавливается чтением сохранённой сессии, поскольку поток OpenCode может не предоставлять идентификаторы для воспроизведения.

Для `POST /session/:id/prompt_async` хранится квитанция на 24 часа по `messageID` в JSON с заявленной длиной до 1 МиБ или по явному `Idempotency-Key` для тела до 1 МиБ. Подтверждённый 204 можно повторно выдать из квитанции. При неизвестном исходе ответ 409 предлагает свериться с сессией, прежде чем снова отправлять запрос. Шлюз хранит хэши и отметку подтверждения, а не текст промпта. Сессии и побочные эффекты команд остаются под управлением OpenCode. Клиентам без ключа квитанция недоступна.

## Сборка и регрессии вне Codespace

OpenCode включает TypeScript и веб-интерфейс в скомпилированный бинарник. Сборка производится в отдельной среде с той же архитектурой и libc, что у целевого Codespace. Ниже проверенный вариант для Linux x86-64/glibc с Bun 1.4.4, Node.js 24 и Python 3.11+. Сохраните вместе с кандидатом использованный JSON-снимок каталога models.dev и его SHA-256. Снимок становится частью бинарника. Если важна точная версия офлайн-каталога, используйте согласованный снимок прежней установки.

```bash
set -euo pipefail
REVIEW=/absolute/path/to/beauty-reels-bot
STOCK=/absolute/path/to/original/opencode-1.19.6
CATALOG=/absolute/path/to/reviewed-models-dev-api.json
test "$(bun --version)" = 1.4.4
test -r "$CATALOG"
sha256sum "$CATALOG"

BUILD="$(mktemp -d)"
git clone --depth 1 --branch v1.19.6 https://github.com/anomalyco/opencode.git "$BUILD/source"
test "$(git -C "$BUILD/source" rev-parse HEAD)" = f4e363c8295fa90a03dddc451882fffe8fbce357
PATCH="$REVIEW/patches/opencode-v1.19.6-interrupted-instance-cache.patch"
git -C "$BUILD/source" apply --check "$PATCH"
git -C "$BUILD/source" apply "$PATCH"
(
  cd "$BUILD/source"
  bun install --frozen-lockfile
  env -u OPENCODE_RELEASE -u OPENCODE_BUMP OPENCODE_CHANNEL=latest OPENCODE_VERSION=1.19.6 \
    MODELS_DEV_API_JSON="$CATALOG" bun packages/opencode/script/build.ts --single --skip-install
)
CANDIDATE="$BUILD/source/packages/opencode/dist/opencode-linux-x64/bin/opencode"
test "$("$CANDIDATE" --version)" = 1.19.6
sha256sum "$CANDIDATE"

python3 -m unittest discover -s "$REVIEW/tests" -p 'opencode_*.py' -v
cp "$REVIEW/tests/opencode_interrupt_cache.mjs" "$BUILD/source/packages/opencode/.opencode-interrupt-repro.mjs"
node "$BUILD/source/packages/opencode/.opencode-interrupt-repro.mjs"
python3 "$REVIEW/tests/opencode_real_shell_stability.py" "$STOCK" --candidate "$CANDIDATE"
(
  cd "$BUILD/source/packages/opencode"
  CI=1 OPENCODE_DISABLE_AUTOUPDATE=1 OPENCODE_DISABLE_MODELS_FETCH=1 \
    OPENCODE_DISABLE_DEFAULT_PLUGINS=1 bun test --timeout 20000 \
    test/effect/instance-state.test.ts test/server/httpapi-authorization.test.ts \
    test/server/httpapi-instance-route-auth.test.ts test/server/httpapi-event.test.ts \
    test/server/httpapi-session.test.ts test/server/httpapi-promptasync-context.test.ts \
    test/server/httpapi-mcp.test.ts
)
```

Последний тест использует временные HOME, XDG и SQLite, локальный MCP fixture и штатный Shell API. Он сравнивает поведение обоих бинарников после обрыва первого `/command`, проверяет шлюз во время активной shell-команды, затем отрабатывает замену, откат и сверку данных в той же временной установке.

## Применение после одобрения

1. Выберите существующий исполняемый файл, которым пользуется сервер 4096. Сверьте его через `readlink /proc/<PID>/exe` при работающем сервере. Передайте скрипту сам путь или существующую символическую ссылку на него. Кандидат передаётся как отдельный проверенный артефакт. Подставьте SHA-256 из проверки сборки. Скрипт рассчитан на пользовательский Linux ELF и сохраняет режим доступа, группу, расширенные атрибуты и существующую ссылку.
2. Подготовьте приватный каталог вне Git. Укажите фактическую БД и реальные каталоги памяти, Skills и конфигурации MCP. Для нескольких каталогов или проектов повторите соответствующий флаг. Типовой путь БД — `${XDG_DATA_HOME:-$HOME/.local/share}/opencode/opencode.db`. Установка с `OPENCODE_DB` может использовать другой файл. Для внешней памяти через MCP или отдельный сервис подготовьте снимок самого хранилища или сравните его данные штатным read-only способом. Проверка конфигурации и статуса MCP подтверждает только подключение.

```bash
set -euo pipefail
set +x
umask 077
REVIEW=/absolute/path/to/beauty-reels-bot
INSTALLED=/absolute/path/to/current/opencode
CANDIDATE=/absolute/path/to/reviewed/opencode
APPROVED_SHA=sha256_from_reviewed_build
mkdir -p "$HOME/.local/state"
RUN="$(mktemp -d "$HOME/.local/state/opencode-maintenance.XXXXXX")"
set -a
. "$HOME/.config/opencode-server.env"
set +a
AUDIT=(
  --database /absolute/path/to/opencode.db
  --project "$HOME/youtube-factory"
  --memory /absolute/path/to/persistent-memory
  --skills /absolute/path/to/configured-skills
  --mcp-config /absolute/path/to/effective/opencode.json
)
python3 "$REVIEW/scripts/opencode-binary-maintenance.py" check \
  --installed "$INSTALLED" --candidate "$CANDIDATE" --candidate-sha256 "$APPROVED_SHA"
python3 "$REVIEW/scripts/opencode-state-audit.py" capture "$RUN/before" "${AUDIT[@]}" --backup-db
```

Снимок проверяет ожидаемые HTTP 401/200 и версию, активность сессий, идентификаторы сессий и доступность Skills и MCP через API каждого проекта. SQLite backup API создаёт консистентную копию базы. Аудит сверяет строки истории, включая сообщения, части, незавершённый ввод и контекст, а также хэши файлов памяти, Skills и конфигурации MCP. Снимок и БД могут содержать приватные сведения. Храните их в каталоге `$RUN`.

3. В согласованное окно дождитесь завершения задач во всех проектах и остановите согласованный экземпляр штатным способом. Запускайте замену, пока его автозапуск не активен. Скрипт откажет, если найдёт процесс, который использует этот файл. Он сначала делает проверенную по SHA-256 копию и только затем атомарно меняет файл по прежнему пути.

```bash
python3 "$REVIEW/scripts/opencode-binary-maintenance.py" apply \
  --installed "$INSTALLED" --candidate "$CANDIDATE" --candidate-sha256 "$APPROVED_SHA" \
  --backup-dir "$RUN/binary"
```

4. Запустите OpenCode обычным способом с прежними настройками, например уже установленным `$HOME/.local/bin/opencode-guardian.sh`, если он управляет портом 4096 в этой установке. Проверьте, что запущен выбранный файл. После готовности MCP выполните сверку до возобновления работы с сессиями.

```bash
python3 "$REVIEW/scripts/opencode-state-audit.py" capture "$RUN/after" "${AUDIT[@]}"
python3 "$REVIEW/scripts/opencode-state-audit.py" compare "$RUN/before" "$RUN/after"
```

Для отката снова остановите экземпляр в согласованное окно, затем верните сохранённый бинарник. Скрипт сверяет SHA-256 сохранённой и текущей версии, прежде чем заменить файл.

```bash
python3 "$REVIEW/scripts/opencode-binary-maintenance.py" rollback \
  --installed "$INSTALLED" --backup-dir "$RUN/binary"
```

После штатного запуска повторите аудит в новый каталог и сравните с `$RUN/before`. Откат бинарника сохраняет текущую БД и файлы конфигурации. Исходная база доступна отдельно в `$RUN/before/opencode.db`. Шлюз разворачивается отдельно существующим workflow, поэтому для отката шлюза используется его предыдущая проверенная ревизия.

## Восстановление OmniRoute при запуске Codespace

В №344 найден штатный `$HOME/.local/bin/omniroute-guardian.sh`, а порт 20128 был свободен. [Журнал №344](https://github.com/antonov89-gif/beauty-reels-bot/actions/runs/46914742007)

Workflow `opencode-codespace` вызывает [скрипт восстановления](../scripts/restore-omniroute.py) при управляемом запуске через `start` или `open-public`, после подтверждения SSH. Перед интеграцией проверьте сам guardian и вызываемые им скрипты. Согласуйте режим, который поднимает существующий сервис с его текущими настройками и завершает работу launcher. Затем сверенный SHA-256 guardian служит значением Actions variable `OMNIROUTE_GUARDIAN_SHA256`. Без утверждённого значения шаг пропускается. Проверьте правила существующего проброса порта 20128. Workflow допускает только закрытый или приватный порт до и после вызова и не меняет его видимость.

Скрипт использует локальную блокировку. При свободном порте он однократно вызывает проверенный guardian и ждёт ответ `GET http://127.0.0.1:20128/v1/models`. При занятом порте он использует только GET-проверку. HTTP 200 с каталогом подтверждает готовность каталога, а 401/403 подтверждает доступность защищённого endpoint; проверка моделей с рабочими ключами выполняется отдельно. Запуск из IDE напрямую отличается от управляемого запуска через Actions. Для него тот же helper можно вызвать вручную после проверки видимости порта или включить в существующий `postStartCommand` целевого devcontainer после отдельной проверки его настроек.
