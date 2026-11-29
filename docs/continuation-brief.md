# Продолжение работы: подключение OpenCode Mobile → Codespace «special halibut»

Статус на 2026-11-28 (конец сессии-предшественника). Всё выполнимое из той сессии
сделано и влито в main. Остался последний рубеж — доступ токена.

## Подтверждённый диагноз (реальными запросами)

Порт 4096 Codespace `special-halibut-777qqxv64w662xqgv` — **приватный**. Запрос
`https://special-halibut-777qqxv64w662xqgv-4096.app.github.dev/global/health`
возвращает HTML-страницу входа GitHub вместо JSON API OpenCode → ошибка
мобильного приложения «Expected JSON, got HTML». Решение: Basic auth OpenCode
(новый пароль) → проверка защиты всех API → только потом порт public.
Подробности: `docs/opencode-mobile-runbook.md`.

## Главная проблема предыдущей сессии: токен Arena не видит нужные репозитории

`gh api /user/repos` показывал только `beauty-reels-bot` и `telegram-reels-bot`.
Запросы к `youtube-content-factory` и к Codespace — 403 «Resource not accessible
by integration». Список репозиториев фиксируется в токене в момент подключения
GitHub и НЕ обновляется внутри сессии (смена ветки не помогает).

### ПЕРВЫЙ ШАГ новой сессии — проверить токен:

```bash
gh api '/user/repos?per_page=100' --jq '.[].full_name'
gh api /user/codespaces/special-halibut-777qqxv64w662xqgv --jq '.state'
```

Если `youtube-content-factory` виден и Codespace отвечает — сразу выполнять план
ниже. Если нет — пользователь должен в окне авторизации GitHub при переподключении
Arena ОТМЕТИТЬ `antonov89-gif/youtube-content-factory` (или All repositories) и
создать новую сессию. Запасной путь — раздел «План Б».

## План выполнения (как только доступ получен)

Порядок обязателен (требование пользователя): **пароль до открытия порта**,
ничего не удалять, новый сервер не создавать.

1. **Доступ**: `gh codespace list`; состояние codespace; доступ к
   `youtube-content-factory`.
2. **Бэкап** данных локально в Codespace: `~/.config/opencode`,
   `~/.local/share/opencode` (сессии, модели, Skills, MCP, проекты) — ничего
   не удалять.
3. **Пароль**: прочитать переменную `OPENCODE_SERVER_PASSWORD` из секретов
   Codespaces пользователя (github.com/settings/codespaces). Проверить, что она
   доступна в codespace (`printenv OPENCODE_SERVER_PASSWORD`); если нет —
   попросить пользователя создать секрет и перезапустить codespace.
   Пароль НЕ хранить в Notion, публичном репозитории, логах и чате.
4. **Basic auth** (порт ещё закрыт): `scripts/codespace-apply.sh` с guardian —
   перезапуск `opencode serve` с паролем.
5. **Проверка защиты ВСЕХ API-эндпоинтов** реальными запросами (curl):
   без пароля — отказ (401) на `/global/health`, `/session`, `/event`,
   `/file`, `/doc`, `/config`, `/project`, `/path`, `/find`, `/agent`, `/skill`;
   с паролем — корректный JSON. Если что-то открыто — закрыть до открытия порта.
6. **Только затем** порт 4096 → public:
   `gh api -X PATCH /user/codespaces/special-halibut-777qqxv64w662xqgv/ports/4096 -f visibility=public`
7. **Финальная проверка** публичного URL: с паролем → JSON; без → 401.
8. **Guardian**: автозапуск (cron/bashrc/systemd — что доступно), idle 60 мин,
   хранение 30 дней.
9. Выдать пользователю карточку приложения: URL
   `https://special-halibut-777qqxv64w662xqgv-4096.app.github.dev`, логин
   `opencode`, пароль из секрета.

Скрипты готовы и идемпотентны: `scripts/opencode-guardian.sh`,
`scripts/codespace-apply.sh`, `scripts/remote-apply.sh`.

## План Б (если токен Arena снова не видит youtube-content-factory)

Управление через GitHub Actions (workflow `docs/opencode-codespace.workflow.yml`,
активируется копированием в `.github/workflows/` через веб-интерфейс GitHub):

1. Пользователь создаёт fine-grained PAT: github.com/settings/tokens?type=beta →
   Codespaces: Read and write (только beauty-reels-bot) — в Safari.
2. Пользователь добавляет секреты репозитория beauty-reels-bot:
   `CODESPACES_PAT` (токен) и `OPENCODE_SERVER_PASSWORD` (новый пароль OpenCode —
   придумывает пользователь, вводится также в приложение).
3. Пользователь копирует `docs/opencode-codespace.workflow.yml` в
   `.github/workflows/opencode-codespace.yml` через веб (Add file).
4. Запуск workflow действием `ensure-running` — он выполнит весь настройку
   (пароль, автозапуск, проверки) силами runner'а.

Этот путь не зависит от токена Arena вообще.

## Что запрещено требованиями пользователя

- Пароль: не в Notion, не в публичном репозитории, не в логах, не в чате.
- Не открывать публичный порт до подтверждения парольной защиты API.
- Не создавать новый сервер/codespace, не удалять существующие данные.
- Восстановление подключения — кнопкой (Actions), без cron (расход часов).
- GitHub Actions настроить ПОСЛЕ восстановления подключения приложения.
