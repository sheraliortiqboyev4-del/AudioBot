# Audio Tools Telegram Bot

Приватный Telegram-бот для базовой работы с аудио и видео без интеграции с YouTube.

## Что умеет

- принимать audio, voice, video и audio/video документы;
- показывать карточку текущего файла до отправки результата;
- менять аудио-метаданные: название, исполнитель, альбом;
- сохранять и заменять аватарку/обложку аудиофайла;
- объединять до 20 аудиофайлов в порядке отправки;
- добавлять voice tag в начало аудиотрека;
- добавлять зацикленную фоновую музыку и отдельно регулировать её громкость;
- добавлять по 2 или 3 секунды тишины в начало и конец аудио;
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

Локально, в папке проекта. Исходный `origin` можно оставить без изменений:

```bash
git remote add audiobot-target https://github.com/sheraliortiqboyev4-del/AudioBot.git
git push -u audiobot-target main
```

Если remote уже добавлен, повторно добавлять его не нужно. Для приватного репозитория настрой SSH-ключ на VPS или используй HTTPS-аутентификацию GitHub.

На Ubuntu/Debian VPS сначала установи Git, Docker Engine и плагин Docker Compose. Затем:

```bash
git clone https://github.com/sheraliortiqboyev4-del/AudioBot.git
cd AudioBot
cp .env.example .env
chmod 600 .env
nano .env
sudo docker compose up -d --build
sudo docker compose ps
sudo docker compose logs -f --tail=100 audio-tools-bot
```

В `.env` укажи настоящий `BOT_TOKEN`, `ACCESS_MODE=invite` и уникальный `INVITE_CODE`; секреты не добавляй в Git. FFmpeg устанавливается внутри Docker-образа, отдельно на хосте он не нужен. Бот использует long polling и не открывает входящие порты. Не запускай одновременно два экземпляра с одним токеном.

## Обновление на сервере

```bash
cd AudioBot
git pull --ff-only
sudo docker compose up -d --build
sudo docker compose ps
sudo docker compose logs -f --tail=100 audio-tools-bot
```

Если менялся только `.env`, достаточно:

```bash
sudo docker compose up -d
```

Если менялся код или зависимости, используй пересборку:

```bash
sudo docker compose up -d --build
```

## Запуск через PM2 без Docker

Этот вариант запускает Python-процесс напрямую через PM2; одновременно запускать его и Docker-контейнер с тем же токеном нельзя. На Ubuntu/Debian установи системные зависимости:

```bash
sudo apt update
sudo apt install -y git ffmpeg python3 python3-venv python3-pip
pm2 -v
```

Если репозиторий ещё не клонирован:

```bash
git clone https://github.com/sheraliortiqboyev4-del/AudioBot.git ~/AudioBot
```

Затем подготовь окружение:

```bash
cd ~/AudioBot
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
chmod 600 .env
nano .env
```

В `.env` укажи настоящий `BOT_TOKEN`, `ACCESS_MODE=invite` и уникальный `INVITE_CODE`. Не добавляй `.env` в Git. Запусти процесс:

```bash
pm2 start ecosystem.config.cjs
pm2 status
pm2 logs audio-tools-bot --lines 100
pm2 startup
```

Выполни команду `sudo ...`, которую напечатает `pm2 startup`, затем сохрани список процессов для восстановления после перезагрузки:

```bash
pm2 save
```

Для обновления:

```bash
cd ~/AudioBot
git pull --ff-only
.venv/bin/python -m pip install -r requirements.txt
pm2 restart audio-tools-bot --update-env
pm2 logs audio-tools-bot --lines 100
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

Для объединения нажми `Объединить аудио`: текущий трек будет первым. Отправь остальные треки по порядку и нажми `Объединить` под сообщением о добавленном файле. Можно объединить до 20 файлов.

Кнопка `Добавить voice tag` попросит отправить аудио или voice-файл, который будет добавлен в начало текущего трека.

Кнопка `Добавить фоновую музыку` попросит отправить фоновый аудиофайл. Он будет повторяться до конца основного трека. Начальная громкость — 20%; кнопки `Фон −10%` и `Фон +10%` меняют её, а нажатие на значение позволяет ввести процент от 0 до 100.

Кнопки `Тишина по 2 секунды` и `Тишина по 3 секунды` добавляют выбранную паузу в начало и конец трека. Результат сохраняется в MP3.

8. Для обрезки отправь интервал:

```text
00:10-01:25
```

или в секундах:

```text
10-85
```

Кнопка `Аватарка` принимает обычное фото и встраивает его как обложку аудио. Обложки хорошо поддерживаются в MP3 и M4A. WAV обычно не хранит такие обложки, поэтому для файла с аватаркой лучше использовать MP3 или M4A.

При первом запуске выбери язык — русский или узбекский. Выбор сохраняется для пользователя в `authorized_users.json`; изменить его можно командой `/language`.

## Временные файлы

Файлы хранятся в `./data/tmp` внутри volume и автоматически очищаются. По умолчанию активные временные файлы живут 360 минут:

```env
TEMP_TTL_MINUTES=360
```
