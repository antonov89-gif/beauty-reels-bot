# OpenCode на iPhone: запуск Codespace по запросу

Codespace «special halibut» (создан из `github/codespaces-blank`, владелец antonov89-gif)
останавливается сам после простоя. Пока он остановлен, адрес приложения отвечает 404.
Это ожидаемо: восстановление запускается отсюда.

## 1. Разбудить с iPhone (3–4 нажатия)

1. Закладка в Safari (сделать один раз):
   `https://github.com/antonov89-gif/beauty-reels-bot/actions/workflows/opencode-codespace.yml`
2. Открыть закладку → **Run workflow** → Branch: **main** → action: **ensure-running** → **Run workflow**.
3. Подождать 2–4 минуты. Открыть запуск → **Summary**: там состояние и адрес.
4. Открыть приложение OpenCode. Адрес `https://special-halibut-777qqxv64w662xqgv-4096.app.github.dev`,
   логин `opencode`, пароль — тот же, что в секрете `OPENCODE_SERVER_PASSWORD`.

Что делает `ensure-running`:
* если Codespace остановлен — запускает его и ждёт состояния Available;
* если OpenCode уже работает и порт открыт — ничего не переустанавливает и не переключает;
* иначе восстанавливает сервер с паролем (перезапуск, без переустановки), сохраняя данные;
* проверяет авторизацию **до** открытия порта, затем открывает порт и проверяет снаружи;
* при ошибке порт возвращается в private.

Остановить вручную (экономия часов): та же страница → action **stop**.
Проверить состояние без изменений: action **status** (показывает состояние, таймаут простоя
и время последнего использования).

## 2. Ярлык «Разбудить» одним нажатием (опционально)

Нужен отдельный токен, который может только запускать workflow этого репозитория.
Токен не должен давать доступа к Codespaces или секретам.

1. Safari → https://github.com/settings/personal-access-tokens/new
2. Token name: `opencode-wake`; Expiration: 90 days.
3. Resource owner: **antonov89-gif**; Repository access: **Only select repositories** → **beauty-reels-bot**.
4. Repository permissions: **Actions** → *Read and write*. Всё остальное — *No access*.
5. Generate token, скопировать (показывается один раз). Не отправлять в чат.
6. Приложение «Команды» (Shortcuts) → новый ярлык:
   * **Получить содержимое URL**: `https://api.github.com/repos/antonov89-gif/beauty-reels-bot/actions/workflows/opencode-codespace.yml/dispatches`
   * Метод: **POST**
   * Заголовки:
     * `Accept`: `application/vnd.github+json`
     * `Authorization`: `Bearer ` + токен (вставить один раз)
     * `X-GitHub-Api-Version`: `2022-11-28`
   * Тело (JSON): `{"ref":"main","inputs":{"action":"ensure-running"}}`
7. Добавить ярлык на экран «Домой». Успешный ответ — код **204** (пустой ответ).

Внимание: этот вариант не проверен в песочнице (нет доступа к iPhone). Проверьте код ответа
при первом запуске. Если токен утечёт — отозвать его на странице токенов GitHub.

## 3. Настройки, которые снижают расход часов

* https://github.com/settings/codespaces → **Default idle timeout**: 30 минут (диапазон 5–240).
  Это значение применяется к **новым** Codespace. Существующий Codespace его не меняет через API;
  текущий таймаут показывает action **status** (`idle_timeout_minutes`).
* Максимальное время жизни Codespace — 12 часов независимо от таймаута простоя.
* Неактивность определяется по правкам в редакторе и выводу терминала. Документация GitHub
  не говорит, что трафик порта продлевает сессию. Поэтому после паузы в приложении Codespace
  может остановиться — тогда нужен ensure-running.

## 4. Что не делается и почему

* **Автозапуск при старте Codespace** самим Codespace невозможен без `devcontainer.json`
  в репозитории, из которого он создан. Этот репозиторий — `github/codespaces-blank`, менять его нельзя.
  Поэтому восстановление запускается снаружи (Actions).
* **Расписание (cron)** не включено: оно будило бы Codespace и тратило бы часы.
  Включить можно раскомментировав `schedule` в workflow, если понадобится.
* **Внешний endpoint с Google Apps Script или другим сервисом** не рекомендован: он держал бы
  токен с правом запуска вне GitHub. Вариант с токеном `opencode-wake` (шаг 2) даёт то же
  с меньшим числом движущихся частей.

## 5. Данные

Сессии, модели, MCP, Skills, проекты, плагины, настройки и базы OpenCode не удаляются
и не пересоздаются. Перед установкой делается бэкап (`~/opencode-backups`, права 600),
файл пароля в бэкап не попадает. OpenCode не переустанавливается: при восстановлении
перезапускается только сервер.
