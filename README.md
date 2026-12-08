# ultroid-lite — юзербот для Telegram

Компактный юзербот в духе [Ultroid](https://github.com/TeamUltroid/Ultroid): префикс `.`,
плагины в папке `plugins/`, роли (owner / sudo / user), настройки аккаунта и запуск на
бесплатном хостинге. Написан на Telethon.

## Важно перед стартом

1. **Смени `api_id` / `api_hash`.** Те, что лежат в `.env`, были опубликованы в переписке —
   их нужно перевыпустить на <https://my.telegram.org> (удалить приложение и создать новое),
   иначе чужой человек сможет войти под твоим аккаунтом.
2. Файл `.env`, строка сессии и `GITHUB_TOKEN` — секреты. Не коммить их в репозиторий
   (`.env` уже в `.gitignore`).
3. Юзербот нарушает ToS Telegram. Не используй его для спама и рассылок — аккаунт заблокируют.

## Локальный запуск

```powershell
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt

python gen_session.py        # ввести номер и код из Telegram
# строка сессии сама запишется в .env -> SESSION

python main.py
```

На Windows можно просто запустить `get_session.bat` двойным кликом.

На Linux/macOS: `python3 -m venv venv && source venv/bin/activate`.

Переменные окружения (`.env`):

| Переменная | Назначение |
|---|---|
| `API_ID`, `API_HASH` | с my.telegram.org |
| `SESSION` | строка сессии из `gen_session.py` |
| `OWNER_ID` | твой ID (необязательно, определится автоматически) |
| `SUDO_USERS` | ID через запятую — sudo без записи в базу |
| `PREFIX` | префикс команд, по умолчанию `.` |
| `PORT` | порт веб-сервера (Render подставляет сам) |
| `GITHUB_TOKEN`, `GITHUB_REPO` | хранилище настроек и плагинов (см. ниже) |
| `GITHUB_BRANCH` | ветка хранилища, по умолчанию `main` |

## Деплой на Render (бесплатно)

Бесплатный веб-сервис Render засыпает через 15 минут без входящих запросов, а его диск
временный: при деплое, перезапуске и пробуждении все файлы пропадают. Поэтому настройки,
роли и добавленные плагины бот хранит в отдельном приватном репозитории GitHub и
восстанавливает при каждом старте.

### Автоматически: один запуск

Если есть аккаунты на GitHub и Render, весь деплой делает скрипт:

```powershell
python deploy.py      # или двойной клик по deploy.bat
```

Он спросит два ключа и дальше сам: создаст оба репозитория, зальёт код, поднимет Web
Service на Render (Free, авто-деплой выключен), подставит все переменные и выдаст ссылку
для входа в Telegram. Отчёт сохраняется в `deploy_report.json`.

- `GITHUB_TOKEN` — github.com/settings/tokens, classic, галочка `repo`.
- `RENDER_API_KEY` — dashboard.render.com → Settings → API Keys.

Дальше вручную: открыть ссылку входа, ввести код из Telegram и (по желанию) добавить
пингер UptimeRobot. Ниже — те же шаги вручную, если автоматика не подходит.

### Шаг 1. Репозиторий с кодом

1. Создай на GitHub приватный репозиторий, например `ultroid-lite`.
2. Залей в него файлы проекта (без `.env`, `db.json` и `venv`).

Через Git:

```powershell
git init
git add .
git commit -m "ultroid-lite"
git remote add origin https://github.com/ТВОЙ_ЛОГИН/ultroid-lite.git
git push -u origin main
```

Или без Git: в репозитории нажать **Add file → Upload files** и перетащить папки
`plugins`, `userbot` и файлы `main.py`, `gen_session.py`, `requirements.txt`,
`render.yaml`, `Procfile`, `Dockerfile`, `.gitignore`, `README.md`.

### Шаг 2. Репозиторий для настроек

1. Создай ещё один приватный репозиторий, например `ultroid-state`. При создании включи
   **Add a README file**, чтобы появилась ветка `main`.
2. GitHub → Settings → Developer settings → Personal access tokens → Fine-grained tokens →
   Generate new token.
3. Repository access: **Only select repositories** → выбрать `ultroid-state`.
4. Permissions → Repository permissions → **Contents: Read and write**.
5. Скопировать токен (он показывается один раз).

### Шаг 3. Сервис на Render

1. <https://dashboard.render.com> → New → **Web Service** → подключить репозиторий с кодом.
2. Настройки:
   - Runtime: **Python 3**
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `python main.py`
   - Instance Type: **Free**
   - Auto-Deploy: **No** (иначе коммиты бота в хранилище будут перезапускать сервис)
3. Environment → добавить:

   | Key | Value |
   |---|---|
   | `API_ID` | с my.telegram.org |
   | `API_HASH` | с my.telegram.org |
   | `SESSION` | строка из `gen_session.py` |
   | `OWNER_ID` | твой ID |
   | `GITHUB_TOKEN` | токен из шага 2 |
   | `GITHUB_REPO` | `ТВОЙ_ЛОГИН/ultroid-state` |
   | `LOGIN_SECRET` | любая длинная случайная строка (см. ниже) |

4. Create Web Service и дождаться в логах строки `Вход выполнен`.

### Шаг 4. Вход в аккаунт через браузер

Если с твоего компьютера Telegram заблокирован, входить локально не нужно: на Render
доступ к Telegram открыт, поэтому бот может получить сессию сам.

1. Придумай `LOGIN_SECRET` — длинную случайную строку (например, 32 символа) и добавь
   её в Environment на Render.
2. После деплоя открой `https://ТВОЙ-СЕРВИС.onrender.com/login/ТВОЙ_СЕКРЕТ`.
3. Введи номер телефона → код придёт в приложение Telegram (чат «Telegram», не СМС).
4. Если включена двухэтапная аутентификация, введи облачный пароль.

Сессия сохранится в репозитории настроек и бот запустится сам. Страница входа работает
только пока сессии нет; после успешного входа она закрывается.

### Шаг 5. Не дать боту уснуть

1. Зарегистрироваться на <https://uptimerobot.com> (бесплатно, карта не нужна).
2. New Monitor → HTTP(s) → URL вида `https://ultroid-lite.onrender.com/` → интервал 5 минут.
3. Пока пинги идут, инстанс не засыпает. Если пингер отключится, бот уснёт и проснётся
   только от входящего запроса (около минуты).

Проверка: напиши себе в «Избранное» `.ping` — бот ответит.

### Если Telegram заблокирован на твоей машине

- `TRANSPORT=obfuscated` (по умолчанию) маскирует трафик и часто проходит там, где
  обычное соединение обрывается.
- `PROXY=socks5://127.0.0.1:1080` или `PROXY=http://127.0.0.1:7890` — если VPN работает
  в режиме локального прокси.
- `LOGIN_SECRET` — вход через браузер на хостинге, VPN не нужен вообще.

### Ограничения бесплатного тарифа

- 512 МБ ОЗУ и 0.1 CPU — юзерботу хватает.
- 750 часов инстанса в месяц — на один сервис хватает.
- Логи и файлы живут только до следующего перезапуска.
- Первый запрос после сна выполняется около минуты.

Альтернатива Render — Koyeb: те же ограничения (засыпание, временный диск), настройка
через GitHub и переменные окружения, порт берётся из `PORT`.

## Команды

Префикс по умолчанию `.`, меняется через `.setprefix`.

**Ядро:** `.ping`, `.alive`, `.help [команда]`, `.id`, `.info`, `.uptime`, `.restart`,
`.eval`, `.exec`

**Профиль:** `.setpic` (ответ на фото), `.delpfp [n|all]`, `.poto [n]`, `.setgpic`,
`.setname Имя // Фамилия`, `.setbio текст`, `.setusername имя`

**Настройки:** `.setprefix !`, `.setvar ключ значение`, `.getvar`, `.delvar`, `.vars`

**Роли:** `.addsudo <user>`, `.delsudo <user>`, `.addrole <user> [sudo|user]`,
`.delrole <user>`, `.roles`

**Плагины:** `.addplugin имя` (код в реплае или в том же сообщении), `.delplugin имя`,
`.loadplugin`, `.unloadplugin`, `.listplugins`, `.reload`, `.install <url>`

**Модули Hikka / Heroku:** `.loadmod [имя]` (ответ на `.py` или на код),
`.dlmod <url>`, `.unloadmod имя`, `.delmod имя`, `.mods`, `.reload`

**Оформление:** `.setbanner` (ответ на фото или ссылка), `.banner on|off`,
`.delbanner`, `.setbot <токен>` (бот-помощник для кнопок)

**Админка:** `.ban`, `.unban`, `.kick`, `.mute`, `.unmute`, `.promote [титул]`,
`.demote`, `.del`, `.purge`

**AFK:** `.afk причина`, `.unafk`

Роли: `owner` — всё; `sudo` — всё, кроме команд владельца (плагины, роли, eval, префикс);
`user` — только команды с `role="user"` (`ping`, `help`, `id`, `info`, `poto`).

## Свой плагин

`.addplugin hello` в реплае на сообщение с кодом (или файлом `.py`):

```python
from userbot import command, respond

@command("hello", role="user")
async def hello(event, args):
    """Поздороваться: .hello имя"""
    await respond(event, f"Привет, {args or 'мир'}!")
```

Команда появится сразу, без перезапуска, и сохранится в репозитории настроек.
Удалить — `.delplugin hello`. Встроенные плагины после нового деплоя возвращаются
из репозитория с кодом — чтобы удалить их навсегда, убери файл из репозитория.

Доступно в плагинах: `command`, `respond`, `db`, `config`, `get_target`, `mention`,
`get_role`, `owner_id`, `prefix`, `REGISTRY`.

## Модули Hikka / Heroku

Модули из `modules/` — это обычные файлы чужих юзерботов. Поддерживаются
`loader.Module`, `@loader.command`, `@loader.watcher`, `@loader.loop`,
`loader.ModuleConfig` / `loader.ConfigValue`, `utils.answer`, `utils.get_args`
и импорты `hikkatl` / `herokutl` (подменяются на Telethon).

```python
from .. import loader, utils
from hikkatl.types import Message


class HelloMod(loader.Module):
    strings = {"name": "Hello", "hello": "Hi", "ru": {"hello": "Привет"}}

    @loader.command(ru_doc="Поздороваться")
    async def hellocmd(self, message: Message):
        await utils.answer(message, self.strings["hello"])
```

Загрузка: ответь на `.py`-файл командой `.loadmod` (или `.dlmod <ссылка>`).
Модули и настройки синхронизируются с репозиторием состояния.

## Кнопки и баннер

Кнопки рисует бот-помощник: создай бота у @BotFather, включи инлайн-режим
(`/setinline`) и положи токен в `BOT_TOKEN` в `.env` (или `.setbot <токен>`).
После этого `.help` открывается меню с кнопками, а ответы идут с баннером —
картинка задаётся через `.setbanner` (ответ на фото или ссылка).

## Структура

```
main.py            запуск + веб-сервер для хостинга
gen_session.py     генератор строки сессии
userbot/           ядро: конфиг, база, роли, диспетчер, загрузчик, синхронизация с GitHub
userbot/compat/    совместимость с модулями Hikka / Heroku
plugins/           команды
modules/           модули Hikka / Heroku
assets/banner.jpg  баннер для ответов
db.json            настройки и роли (создаётся автоматически)
```
