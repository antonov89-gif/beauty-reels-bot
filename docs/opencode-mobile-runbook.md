# Восстановление подключения OpenCode Mobile → Codespace «special halibut»

Дата подготовки: 2026-11-28. Статус: **готово к применению**, требуется одно действие
пользователя (расширение доступа GitHub) — см. раздел 3.

---

## 1. Диагноз проблемы (подтверждено реальными проверками)

**Симптомы:** через Safari OpenCode работает, а мобильное приложение получает
«HTTP 200 Expected JSON, got HTML» или «HTTP 404».

**Корневая причина (доказана):** порт 4096 в Codespace сейчас **приватный**.
При обращении по URL

```
https://special-halibut-777qqxv64w662xqgv-4096.app.github.dev/global/health
```

GitHub перехватывает запрос и возвращает **HTML-страницу входа «Sign in to GitHub»**
(проверено реальным запросом — вместо JSON пришла страница логина с redirect на
`github.com/codespaces/auth/special-halibut-...`). Мобильное приложение ожидает JSON
от API OpenCode (`/global/health`, `/session`, `/event`), получает HTML → ошибка.

Почему Safari работает: в Safari есть cookie-сессия GitHub, поэтому запрос проходит
«стену авторизации», а у мобильного приложения cookie нет.

Дополнительный фактор риска: ранее использовавшийся пароль сервера считается
скомпрометированным («утёк») и подлежит замене.

## 2. Схема решения (без новых серверов, без платных сервисов)

```
iPhone (OpenCode Mobile)
   │  HTTPS + Basic auth (opencode / новый пароль)
   ▼
https://special-halibut-777qqxv64w662xqgv-4096.app.github.dev   ← защищённый туннель
   │                                                             GitHub (TLS),
   ▼                                                             порт 4096 = public
Codespace «special halibut»
   └── opencode serve (1.19.6, V1 API) + Basic auth OPENCODE_SERVER_PASSWORD
```

Почему так:
* **Порт public** убирает HTML-стену GitHub — приложение получает прямой JSON API.
* **Basic auth самого OpenCode** (пользователь `opencode` + пароль) — нативно
  поддерживается мобильными клиентами OpenCode; это и есть замена утёкшего пароля.
* **HTTPS через `app.github.dev`** — трафик зашифрован; отдельный туннель
  (Cloudflare/ngrok) не нужен, GitHub уже даёт защищённый проброс порта.
* **Guardian-скрипт** (`scripts/opencode-guardian.sh`) поднимает OpenCode
  автоматически и проверяет здоровье (ответ должен быть JSON).
* **GitHub Actions** (`opencode-codespace.yml`) — кнопки запуска/восстановления
  с iPhone через приложение GitHub.

Альтернатива «приватный порт + заголовок X-Github-Token» отклонена: токен GitHub
меняется при каждом перезапуске Codespace, приложение пришлось бы перенастраивать.

## 3. Что нужно сделать пользователю (один раз, только Safari — без терминала)

### 3.1. Расширить доступ подключённого GitHub (обязательно)

Сейчас токен GitHub, подключённый к Arena, видит только репозитории
`beauty-reels-bot` и `telegram-reels-bot`. Нужен доступ к `youtube-content-factory`
(и к Codespaces).

1. В Safari открыть **https://github.com/settings/installations**
2. Найти установку **Arena** (Arena.ai) → **Configure**
3. **Repository access** → *Only select repositories* → добавить
   **antonov89-gif/youtube-content-factory** (лучше также beauty-reels-bot) → **Save**
4. Если GitHub предложит обновить права (Permissions) с запросом **Codespaces** —
   подтвердить (**Update permissions** / **Accept**).

После этого сообщить агенту «доступ готов» — агент выполнит всю настройку
удалённо через GitHub CLI/API.

### 3.2. Создать два секрета в репозитории (для кнопок Actions и нового пароля)

Секреты вводятся **сразу в GitHub** и никогда не отправляются в чат.

**Секрет 1 — токен управления Codespaces (`CODESPACES_PAT`):**

1. Открыть в Safari: **https://github.com/settings/personal-access-tokens/new**
   (владелец должен быть **antonov89-gif**; Codespace создан из шаблона `github/codespaces-blank`,
   поэтому токен НЕ привязан к beauty-reels-bot — нужен доступ ко всем репозиториям аккаунта, см. п. 3)
2. Token name: `opencode-codespace`; Expiration: 90 дней (затем создать новый тем же способом)
3. **Repository access** → **All repositories** (токен получает права только на перечисленные ниже
   разрешения Codespaces; доступа к коду это не даёт)
4. **Repository permissions** (не Account permissions):
   * **Codespaces** → *Read and write* (список, чтение, изменение Codespace, видимость портов)
   * **Codespaces lifecycle admin** → *Read and write* (запуск и остановка: `start`, `stop`)
   * Остальное оставить *No access*
   (классический вариант, если fine-grained не подходит: **https://github.com/settings/tokens/new**,
   единственная галочка **codespace**; у классического токена доступ шире — предпочтительнее fine-grained)
5. **Generate token** → скопировать значение (показывается один раз)
6. Открыть **https://github.com/antonov89-gif/beauty-reels-bot/settings/secrets/actions**
   → **New repository secret** → Name: `CODESPACES_PAT` → Secret: вставить токен → **Add secret**

**Секрет 2 — новый пароль OpenCode (`OPENCODE_SERVER_PASSWORD`):**

1. Придумать сильный пароль (20+ знаков, буквы+цифры+символы). Например, сгенерировать
   на сайте `bitwarden.com/password-generator` (тоже через Safari).
2. Там же, в Secrets → **New repository secret** → Name: `OPENCODE_SERVER_PASSWORD`
   → Secret: придуманный пароль → **Add secret**
3. Этот же пароль позже вводится в мобильном приложении (пользователь `opencode`).

### 3.3. Настройка мобильного приложения OpenCode на iPhone

После того как агент подтвердит настройку, в приложении OpenCode:

| Поле | Значение |
|---|---|
| Connection type | **Manual / Direct** |
| Server URL | `https://special-halibut-777qqxv64w662xqgv-4096.app.github.dev` |
| Username | `opencode` |
| Password | пароль из секрета `OPENCODE_SERVER_PASSWORD` (придуманный вами) |

* URL — **без** добавления `/api` и без `/global/health` (сервер 1.19.x = V1 API, пути в корне).
* В Safari OpenCode теперь спросит логин/пароль: `opencode` / тот же пароль — это нормально.

## 4. Что агент выполнит автоматически после получения доступа

Изменения применяет workflow `opencode-codespace` (Actions), а не скрипт `remote-apply.sh`
(тот теперь только читает состояние). Прежнее описание ниже: удалённое управление через `gh` — работает
из песочницы агента, терминал пользователю не нужен).

1. Диагностика: состояние Codespace, версия opencode, где лежат данные.
2. **Резервная копия** `~/.config/opencode`, `~/.local/share/opencode`, `~/.opencode`
   (локально в Codespace, `~/opencode-backups/`, chmod 600 — сессии, модели, Skills,
   MCP и проекты не удаляются и не изменяются).
3. Порт 4096 → **public** (видимость также закрепляется восстановлением через Actions).
4. Установка **guardian**: автозапуск OpenCode (cron @reboot + ~/.bashrc + systemd,
   что доступно в контейнере), запуск сервера с паролем из секрета/генерацией.
5. Замена пароля: новый пароль активируется, старый перестаёт действовать
   (сервер перезапускается с новым `OPENCODE_SERVER_PASSWORD`).
6. **Реальная проверка результата** запросами:
   * `/global/health` с паролем → должен быть JSON `{"healthy":true,...}`;
   * `/global/health` без пароля → должен быть отказ (401), а не HTML;
   * URL из приложения на iPhone — тот же, проверка идёт по публичному адресу.
7. Параметры Codespace: idle-таймаут 60 мин, хранение остановленного 30 дней.
8. Тест восстановления: остановка и запуск Codespace через API + контроль, что
   OpenCode поднимается сам.

## 5. Эксплуатация с iPhone (GitHub Actions)

Приложение GitHub (или Safari) → **antonov89-gif/beauty-reels-bot** → **Actions** →
**opencode-codespace** → **Run workflow** → выбор действия:

* **ensure-running** — «восстановить подключение»: запустить Codespace (если
  остановлен), поднять OpenCode, проверить API. Это кнопка на случай
  «приложение не подключается».
* **stop** — остановить Codespace (экономия часов бесплатного тарифа).
* **status** — посмотреть состояние.

Автоматическое восстановление по расписанию: в файле
`.github/workflows/opencode-codespace.yml` есть закомментированный `schedule`
(раз в 6 часов). Раскомментируйте (или попросите агента), если нужно автобудить
Codespace — учтите расход часов Codespaces.

Примечание: GitHub сам останавливает Codespace при простое (idle, сейчас будет
выставлено 60 минут). После остановки подключение восстанавливается кнопкой
**ensure-running** (см. выше) — URL и настройки приложения не меняются.

## 6. Безопасность

* Старый пароль сервера **заменён** и считается скомпрометированным; новый пароль
  существует только в: секрете GitHub `OPENCODE_SERVER_PASSWORD`, памяти приложения
  и защищённом файле `~/.config/opencode-server.env` (chmod 600) внутри Codespace.
* Пароль и токены **никогда не отправляются в чат** — только в поля секретов GitHub.
* Порт публичный, но API закрыт Basic auth; трафик — HTTPS (сертификат GitHub).
* `beauty-reels-bot` — публичный репозиторий: в него нельзя класть пароли/данные;
  все скрипты в репозитории секретов не содержат (проверено).
* Резервные копии данных OpenCode хранятся только внутри Codespace (не в git).

## 7. Сохранность данных

| Данные | Где хранятся | Статус |
|---|---|---|
| Сессии | `~/.local/share/opencode` | не трогаются + бэкап |
| Модели/агенты/настройки | `~/.config/opencode` | не трогаются + бэкап |
| Skills, MCP, проекты | `~/.config/opencode` | не трогаются + бэкап |
| Сам сервер | `opencode serve` 1.19.6 | переиспользуется, не переустанавливается |

Пересоздание Codespace/rebuild контейнера **не выполняется** и не требуется.

## 8. Запасной план (если доступ к youtube-content-factory расширить нельзя)

1. Создать секреты `CODESPACES_PAT` и `OPENCODE_SERVER_PASSWORD` (раздел 3.2) —
   workflow сможет управлять Codespace через PAT даже без расширения прав Arena.
2. Запустить workflow **opencode-codespace → ensure-running** (кнопка в Actions).
   Он выполнит всю настройку (скрипты лежат в репозитории) и выведет результат.
3. Настроить приложение на iPhone (раздел 3.3).

То есть путь через Actions+self-service секреты полностью автономен.

---
### Файлы

* `scripts/opencode-guardian.sh` — автозапуск/проверка сервера OpenCode (идемпотентно).
* `scripts/codespace-apply.sh` — полная настройка внутри Codespace (бэкап, хуки, пароль, проверки).
* `scripts/remote-apply.sh` — только чтение состояния Codespace (изменения — через workflow).
* `scripts/check-api.sh` — проверка защиты API (без пароля → 401; с паролем → JSON 200).
* `.github/workflows/opencode-codespace.yml` — кнопки управления с iPhone.
