# Audio Tools Telegram Bot

Приватный Telegram-бот для базовой работы с аудио и видео без интеграции с YouTube.

## Что умеет

- принимать audio, voice, video и audio/video документы;
- показывать карточку текущего файла до отправки результата;
- менять аудио-метаданные: название, исполнитель, альбом;
- сохранять и заменять аватарку/обложку аудиофайла;
- обрезать файл по интервалу, например `00:10-01:25`;
- конвертировать аудио в MP3, M4A и WAV;
- автоматически извлекать аудиодорожку из видео в MP3;
- показывать техническую информацию через `ffprobe`;
- пускать пользователей только через invite deep-link.

## Ограничения под текущий сервер

На сервере из скриншота примерно 1 CPU, 1.79 GB RAM и 39 GB диска. Поэтому настройки по умолчанию консервативные:

- `MAX_INPUT_SIZE_MB=19`
- `MAX_OUTPUT_SIZE_MB=49`
- `MAX_CONCURRENT_JOBS=1`
- Docker-лимит памяти: `768m`
- Docker-лимит CPU: `0.75`

Обычный Telegram Bot API ограничивает скачивание файлов ботом. Если позже нужны файлы сильно больше 20 MB, понадобится локальный Telegram Bot API server и, скорее всего, сервер побольше.

## Создание бота в BotFather

1. Открой `@BotFather`.
2. Выполни `/newbot`.
3. Сохрани токен в `BOT_TOKEN`.
4. Выполни `/setjoingroups` и отключи добавление бота в группы.
5. Не включай inline mode и не публикуй username бота.

Аватарка для BotFather лежит в `assets/bot-avatar.png`.

Полностью гарантированно скрыть обычного Telegram-бота от всех способов поиска только кодом нельзя. В этом проекте доступ защищён на стороне бота: без правильной ссылки вида `https://t.me/<bot_username>?start=<INVITE_CODE>` он не будет обслуживать пользователя.

## Переменные окружения

Скопируй пример:

```bash
cp .env.example .env
```

Заполни:

```env
BOT_TOKEN=123456789:real_botfather_token
ACCESS_MODE=invite
INVITE_CODE=long-random-string-here
ALLOWED_USER_IDS=
MAX_INPUT_SIZE_MB=19
MAX_OUTPUT_SIZE_MB=49
MAX_CONCURRENT_JOBS=1
```

Режимы доступа:

- `ACCESS_MODE=invite`: первый вход только по ссылке `https://t.me/<bot_username>?start=<INVITE_CODE>`.
- `ACCESS_MODE=allowlist`: работают только ID из `ALLOWED_USER_IDS`.
- `ACCESS_MODE=open`: бот открыт всем, не рекомендую для деплоя.

Чтобы узнать свой Telegram user id, напиши боту `/whoami`.

## Локальный запуск через Docker

```bash
docker compose up -d --build
docker compose logs -f audio-tools-bot
```

Остановить:

```bash
docker compose down
```

## Деплой через GitHub

Локально, в этой папке:

```bash
git init
git add .
git commit -m "Initial audio tools bot"
git branch -M main
git remote add origin git@github.com:<your-user>/<your-repo>.git
git push -u origin main
```

На сервере:

```bash
sudo apt update
sudo apt install -y git docker.io docker-compose-plugin
git clone git@github.com:<your-user>/<your-repo>.git
cd <your-repo>
cp .env.example .env
nano .env
docker compose up -d --build
docker compose logs -f audio-tools-bot
```

Этот бот использует long polling и не открывает порты, поэтому не конфликтует с `mtproto-proxy` на `8443` и другим ботом.

## Обновление на сервере

```bash
cd <your-repo>
git pull
docker compose up -d --build
docker compose logs -f audio-tools-bot
```

Если менялся только `.env`, достаточно:

```bash
docker compose up -d
```

Если менялся код или зависимости, используй пересборку:

```bash
docker compose up -d --build
```

## Как пользоваться

1. Открой пригласительную ссылку:

```text
https://t.me/<bot_username>?start=<INVITE_CODE>
```

2. Пришли аудио, voice, видео или медиа-файл документом.
3. Если это видео, бот сразу извлечёт из него аудио в MP3.
4. Бот покажет текущий файл, формат, длительность и метаданные.
5. Выбери действие кнопками. Файл не отправляется автоматически после каждого изменения.
6. Нажми `Получить файл`, когда результат готов.
7. Нажми `Завершить обработку`, чтобы очистить текущий файл.
8. Для обрезки отправь интервал:

```text
00:10-01:25
```

или в секундах:

```text
10-85
```

Кнопка `Аватарка` принимает обычное фото и встраивает его как обложку аудио. Обложки хорошо поддерживаются в MP3 и M4A. WAV обычно не хранит такие обложки, поэтому для файла с аватаркой лучше использовать MP3 или M4A.

## Временные файлы

Файлы хранятся в `./data/tmp` внутри volume и автоматически очищаются. По умолчанию активные временные файлы живут 360 минут:

```env
TEMP_TTL_MINUTES=360
```
