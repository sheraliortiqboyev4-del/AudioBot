from __future__ import annotations

import logging
from pathlib import Path
from typing import Any
from uuid import uuid4

from aiogram import Bot, F, Router
from aiogram.enums import ChatAction
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest, TelegramNetworkError
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.access import AccessStore
from app.config import AppConfig
from app.i18n import set_current_language, tr
from app.keyboards import language_keyboard, operations_keyboard
from app.media import (
    IncomingMedia,
    extract_incoming_media,
    format_bytes,
    format_duration,
    html_escape,
    parse_interval,
    sanitize_filename,
    sanitize_stem,
    with_extension,
)
from app.processor import MediaProcessingError, MediaProcessor
from app.storage import MediaSession, SessionManager

logger = logging.getLogger(__name__)


class EditState(StatesGroup):
    waiting_title = State()
    waiting_artist = State()
    waiting_album = State()
    waiting_cover = State()
    waiting_trim = State()
    waiting_merge_files = State()
    waiting_voice_tag = State()
    waiting_background_music = State()
    waiting_background_volume = State()


def _start_payload(message: Message) -> str | None:
    if not message.text:
        return None
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        return None
    return parts[1].strip() or None


def _welcome_text(config: AppConfig) -> str:
    return tr(
        "Готов работать с аудио и видео.\n\n"
        "Пришли аудио, voice, видео или медиа-файл документом. "
        "Я смогу изменить название, исполнителя и альбом, обрезать файл, "
        "конвертировать аудио, объединять треки, добавлять voice tag и фоновую музыку "
        "с регулировкой громкости, а также извлекать аудиодорожку из видео.\n\n"
        "Язык можно изменить командой /language.\n\n"
        f"Лимиты сейчас: вход до <b>{config.max_input_size_mb} MB</b>, "
        f"выход до <b>{config.max_output_size_mb} MB</b>, "
        f"параллельных обработок: <b>{config.max_concurrent_jobs}</b>."
    )


async def _answer(message: Message, text: str, **kwargs: Any) -> Message:
    return await message.answer(tr(text), **kwargs)


async def _deny_message(message: Message) -> None:
    await _answer(
        message,
        "Это приватный бот. Открой его по пригласительной ссылке или попроси владельца добавить твой user_id."
    )


async def _ensure_message_access(message: Message, access: AccessStore) -> bool:
    user = message.from_user
    set_current_language(access.get_language(user.id) if user else None)
    if user and access.is_authorized(user.id):
        return True
    await _deny_message(message)
    return False


async def _ensure_callback_access(callback: CallbackQuery, access: AccessStore) -> bool:
    user = callback.from_user
    set_current_language(access.get_language(user.id))
    if user and access.is_authorized(user.id):
        return True
    await callback.answer(tr("Нет доступа"), show_alert=True)
    return False


async def _require_session(
    message: Message,
    sessions: SessionManager,
    user_id: int | None = None,
) -> MediaSession | None:
    if user_id is None:
        user_id = message.from_user.id if message.from_user else None
    session = sessions.get(user_id)
    if not session:
        await _answer(message, "Сначала пришли аудио или видео файл.")
        return None
    if not session.path.exists():
        sessions.clear(user_id)
        await _answer(message, "Временный файл уже очищен. Пришли его заново.")
        return None
    return session


def _looks_like_audio_player_file(path: Path) -> bool:
    return path.suffix.lower() in {".mp3", ".m4a"}


def _tag_value(tags: dict, key: str) -> str | None:
    for tag_key, value in tags.items():
        if str(tag_key).lower() == key and value:
            return str(value)
    return None


def _metadata_from_probe(probe: dict) -> tuple[str | None, str | None, str | None]:
    tags = probe.get("format", {}).get("tags") or {}
    return _tag_value(tags, "title"), _tag_value(tags, "artist"), _tag_value(tags, "album")


def _set_probe_metadata(session: MediaSession, probe: dict) -> None:
    title, artist, album = _metadata_from_probe(probe)
    if title:
        session.title = title
    if artist:
        session.artist = artist
    if album:
        session.album = album


def _display_value(value: str | None) -> str:
    return html_escape(value) if value else tr("не задано")


def _has_cover(session: MediaSession) -> bool:
    return bool(session.cover_path and session.cover_path.exists())


def _cover_label(session: MediaSession) -> str:
    if not _has_cover(session):
        return "нет"
    if MediaProcessor.supports_cover(session.path):
        return "есть"
    return "есть, но текущий формат может её не сохранить"


def _codec_label(codec: str | None) -> str:
    if not codec:
        return "unknown"
    labels = {
        "aac": "AAC",
        "mp3": "MP3",
        "opus": "Opus",
        "vorbis": "Vorbis",
        "flac": "FLAC",
        "alac": "ALAC",
        "pcm_s16le": "WAV PCM",
        "h264": "H.264",
        "hevc": "HEVC",
        "vp9": "VP9",
        "av1": "AV1",
    }
    return labels.get(codec.lower(), codec.upper())


def _main_audio_stream(probe: dict) -> dict | None:
    for stream in probe.get("streams", []):
        if stream.get("codec_type") == "audio":
            return stream
    return None


def _main_video_stream(probe: dict) -> dict | None:
    for stream in probe.get("streams", []):
        if stream.get("codec_type") == "video":
            return stream
    return None


def _duration_from_probe(probe: dict) -> float | None:
    value = probe.get("format", {}).get("duration")
    if value:
        try:
            return float(value)
        except (TypeError, ValueError):
            return None
    return None


def _format_label(session: MediaSession, probe: dict) -> str:
    ext = session.path.suffix.lstrip(".").upper() or "файл"
    audio = _main_audio_stream(probe)
    video = _main_video_stream(probe)
    if video:
        video_label = _codec_label(video.get("codec_name"))
        audio_label = _codec_label(audio.get("codec_name")) if audio else "без аудио"
        width = video.get("width")
        height = video.get("height")
        size = f" {width}x{height}" if width and height else ""
        return f"{ext} / {video_label}{size}, аудио {audio_label}"
    if audio:
        return f"{ext} / {_codec_label(audio.get('codec_name'))}"
    return ext


def _technical_stream_lines(probe: dict) -> list[str]:
    lines: list[str] = []
    for stream in probe.get("streams", []):
        codec_type = stream.get("codec_type")
        codec = _codec_label(stream.get("codec_name"))
        if codec_type == "audio":
            rate = stream.get("sample_rate")
            channels = stream.get("channels")
            detail = f"Аудио: {codec}"
            if rate:
                detail += f", {rate} Hz"
            if channels:
                detail += f", {channels} ch"
            lines.append(html_escape(detail))
        elif codec_type == "video":
            width = stream.get("width")
            height = stream.get("height")
            detail = f"Видео: {codec}"
            if width and height:
                detail += f", {width}x{height}"
            lines.append(html_escape(detail))
    return lines


def _session_card(session: MediaSession, probe: dict, technical: bool = False) -> str:
    duration = _duration_from_probe(probe)
    title = "Техническая информация" if technical else "Текущий файл"
    lines = [
        f"<b>{title}</b>",
        f"Файл: <b>{html_escape(session.file_name)}</b>",
        f"Размер: <b>{format_bytes(session.size)}</b>",
        f"Длительность: <b>{format_duration(duration)}</b>",
        f"Формат: <b>{html_escape(_format_label(session, probe))}</b>",
    ]

    if technical:
        fmt = probe.get("format", {})
        if fmt.get("format_long_name"):
            lines.append(f"Контейнер: <b>{html_escape(fmt['format_long_name'])}</b>")
        if fmt.get("bit_rate"):
            try:
                lines.append(f"Битрейт: <b>{int(fmt['bit_rate']) // 1000} kbps</b>")
            except (TypeError, ValueError):
                pass
        lines.extend(_technical_stream_lines(probe))

    if session.kind == "audio":
        lines.extend(
            [
                "",
                "<b>Метаданные</b>",
                f"Название: <b>{_display_value(session.title)}</b>",
                f"Исполнитель: <b>{_display_value(session.artist)}</b>",
                f"Альбом: <b>{_display_value(session.album)}</b>",
                f"Аватарка: <b>{html_escape(_cover_label(session))}</b>",
            ]
        )
        if session.background_music_path:
            lines.append(f"Громкость фоновой музыки: <b>{session.background_volume_percent}%</b>")

    lines.extend(
        [
            "",
            "Файл отправится только по кнопке <b>Получить файл</b>.",
        ]
    )
    return tr("\n".join(lines))


async def _show_session_card(
    message: Message,
    session: MediaSession,
    processor: MediaProcessor,
    technical: bool = False,
) -> None:
    try:
        probe = await processor.probe(session.path)
    except MediaProcessingError as exc:
        await _answer(message, f"Не смог прочитать файл:\n<code>{html_escape(exc)}</code>")
        return
    _set_probe_metadata(session, probe)
    await _answer(message, _session_card(session, probe, technical), reply_markup=operations_keyboard(session))


async def _download_telegram_file(bot: Bot, file_id: str, destination: Path) -> Path:
    telegram_file = await bot.get_file(file_id)
    await bot.download_file(telegram_file.file_path, destination=destination)
    return destination


def _auxiliary_path(session: MediaSession, prefix: str, file_name: str) -> Path:
    return session.work_dir / f"{prefix}_{uuid4().hex}_{sanitize_filename(file_name)}"


async def _download_auxiliary_media(
    bot: Bot,
    session: MediaSession,
    incoming: IncomingMedia,
    config: AppConfig,
    prefix: str,
) -> Path:
    destination = _auxiliary_path(session, prefix, incoming.file_name)
    try:
        await _download_telegram_file(bot, incoming.file_id, destination)
    except (TelegramAPIError, TelegramNetworkError, OSError):
        destination.unlink(missing_ok=True)
        raise

    if destination.stat().st_size > config.max_input_bytes:
        destination.unlink(missing_ok=True)
        raise MediaProcessingError(
            f"Размер файла превышает входной лимит {config.max_input_size_mb} MB."
        )
    return destination


async def _apply_background_mix(
    message: Message,
    sessions: SessionManager,
    processor: MediaProcessor,
    session: MediaSession,
    source_path: Path,
    background_path: Path,
    volume_percent: int,
    user_id: int,
) -> None:
    if processor.semaphore.locked():
        await _answer(message, "Сервер занят другой обработкой. Задача в очереди.")

    async with processor.semaphore:
        await message.bot.send_chat_action(message.chat.id, ChatAction.TYPING)
        await _answer(message, f"Добавляю фоновую музыку с громкостью {volume_percent}%...")
        try:
            output = sessions.output_path(session, f"background_{volume_percent}", ".mp3")
            output_path = await processor.mix_background(
                source_path,
                background_path,
                output,
                volume_percent,
                title=session.title,
                artist=session.artist,
                album=session.album,
            )
            output_path = await _embed_session_cover(processor, session, output_path)
        except MediaProcessingError as exc:
            await _answer(message, f"Не получилось добавить фоновую музыку:\n<code>{html_escape(exc)}</code>")
            return

    updated = sessions.replace_current(
        user_id=user_id,
        path=output_path,
        file_name=with_extension(sanitize_stem(session.file_name), ".mp3"),
        kind="audio",
        mime_type=None,
        title=session.title,
        artist=session.artist,
        album=session.album,
        cover_path=session.cover_path,
        background_source_path=source_path,
        background_music_path=background_path,
        background_volume_percent=volume_percent,
    )
    if updated:
        await _answer(message, "Фоновая музыка добавлена. Громкость можно изменить кнопками или ввести числом.")
        await _show_session_card(message, updated, processor)


async def _load_initial_cover(
    bot: Bot,
    processor: MediaProcessor,
    incoming_thumbnail_file_id: str | None,
    session: MediaSession,
) -> Path | None:
    extracted_cover = session.work_dir / "cover_extracted.jpg"
    cover_path = await processor.extract_cover(session.path, extracted_cover)
    if cover_path:
        return cover_path

    if not incoming_thumbnail_file_id:
        return None

    raw_cover = session.work_dir / "cover_telegram_raw.jpg"
    prepared_cover = session.work_dir / "cover_telegram.jpg"
    try:
        await _download_telegram_file(bot, incoming_thumbnail_file_id, raw_cover)
        return await processor.prepare_cover(raw_cover, prepared_cover)
    except (MediaProcessingError, TelegramAPIError, TelegramNetworkError):
        logger.exception("Failed to load Telegram thumbnail as cover")
        return None


async def _embed_session_cover(processor: MediaProcessor, session: MediaSession, output_path: Path) -> Path:
    if not _has_cover(session) or not processor.supports_cover(output_path):
        return output_path
    cover_output = output_path.with_name(f"{output_path.stem}_cover{output_path.suffix}")
    return await processor.embed_cover(output_path, session.cover_path, cover_output)


async def _send_result(message: Message, session: MediaSession, config: AppConfig) -> None:
    size = session.size
    if size > config.max_output_bytes:
        await _answer(
            message,
            "Файл получился слишком большим для отправки через текущий Bot API: "
            f"<b>{format_bytes(size)}</b>. Лимит настроен: <b>{config.max_output_size_mb} MB</b>."
        )
        return

    input_file = FSInputFile(session.path, filename=session.file_name)
    await message.bot.send_chat_action(message.chat.id, ChatAction.UPLOAD_DOCUMENT)
    try:
        if session.kind == "audio" and _looks_like_audio_player_file(session.path):
            await message.answer_audio(
                audio=input_file,
                title=session.title or Path(session.file_name).stem,
                performer=session.artist,
            )
        else:
            await message.answer_document(document=input_file)
    except TelegramBadRequest:
        logger.exception("Failed to send preferred media type, falling back to document")
        await message.answer_document(document=input_file)

    await _answer(
        message,
        f"Файл отправлен: <b>{html_escape(session.file_name)}</b> ({format_bytes(size)}).\n"
        "Можно продолжить менять этот же файл или завершить обработку.",
        reply_markup=operations_keyboard(session),
    )


async def _process_job(
    message: Message,
    config: AppConfig,
    sessions: SessionManager,
    processor: MediaProcessor,
    label: str,
    job,
    output_name: str,
    kind: str | None = None,
    title: str | None = None,
    artist: str | None = None,
    album: str | None = None,
    user_id: int | None = None,
    preserve_background_mix: bool = False,
) -> None:
    if user_id is None:
        user_id = message.from_user.id if message.from_user else None
    session = await _require_session(message, sessions, user_id=user_id)
    if not session or user_id is None:
        return

    if processor.semaphore.locked():
        await _answer(message, "Сервер сейчас занят другой обработкой. Я поставил задачу в очередь.")

    async with processor.semaphore:
        await message.bot.send_chat_action(message.chat.id, ChatAction.TYPING)
        await _answer(message, f"{label}...")
        try:
            output_path = await job(session)
            output_path = await _embed_session_cover(processor, session, output_path)
        except MediaProcessingError as exc:
            await _answer(message, f"Не получилось обработать файл:\n<code>{html_escape(exc)}</code>")
            return

        output_name = sanitize_filename(output_name, fallback=output_path.name)
        if output_path.suffix and Path(output_name).suffix.lower() != output_path.suffix.lower():
            output_name = with_extension(sanitize_stem(output_name), output_path.suffix)
        updated = sessions.replace_current(
            user_id=user_id,
            path=output_path,
            file_name=output_name,
            kind=kind,
            mime_type=None,
            title=title,
            artist=artist,
            album=album,
            cover_path=session.cover_path,
            background_source_path=session.background_source_path if preserve_background_mix else None,
            background_music_path=session.background_music_path if preserve_background_mix else None,
            background_volume_percent=session.background_volume_percent if preserve_background_mix else None,
        )
        if updated:
            await _answer(message, "Готово. Текущее состояние файла:")
            await _show_session_card(message, updated, processor)


def create_router(
    config: AppConfig,
    access: AccessStore,
    sessions: SessionManager,
    processor: MediaProcessor,
) -> Router:
    router = Router()

    @router.message(Command("start"))
    async def start(message: Message, state: FSMContext) -> None:
        await state.clear()
        user = message.from_user
        if not user:
            return

        language = access.get_language(user.id)
        set_current_language(language)
        payload = _start_payload(message)
        if (
            not access.is_authorized(user.id)
            and config.access_mode == "invite"
            and payload
            and payload == config.invite_code
        ):
            access.authorize(user.id, user.username, user.full_name)
        if access.is_authorized(user.id):
            if language is None:
                await _answer(
                    message,
                    "Tilni tanlang / Выберите язык",
                    reply_markup=language_keyboard(),
                )
            else:
                await _answer(message, _welcome_text(config))
            return

        if language is None:
            await _answer(
                message,
                "Tilni tanlang / Выберите язык",
                reply_markup=language_keyboard(),
            )
        else:
            await _deny_message(message)

    @router.message(Command("help"))
    async def help_command(message: Message) -> None:
        if not await _ensure_message_access(message, access):
            return
        await _answer(message, _welcome_text(config))

    @router.message(Command("language"))
    async def language_command(message: Message) -> None:
        if not await _ensure_message_access(message, access):
            return
        await _answer(
            message,
            "Tilni tanlang / Выберите язык",
            reply_markup=language_keyboard(),
        )

    @router.callback_query(F.data.startswith("lang:"))
    async def choose_language(callback: CallbackQuery, state: FSMContext) -> None:
        if not callback.message:
            return
        user = callback.from_user
        language = callback.data.partition(":")[2]
        if language not in {"ru", "uz"}:
            await callback.answer(tr("Проверьте значение."), show_alert=True)
            return

        access.set_language(user.id, language)
        set_current_language(language)
        await state.clear()
        await callback.answer()
        if access.is_authorized(user.id):
            await _answer(callback.message, _welcome_text(config))
        else:
            await _deny_message(callback.message)

    @router.message(Command("limits"))
    async def limits(message: Message) -> None:
        if not await _ensure_message_access(message, access):
            return
        await _answer(
            message,
            f"Вход: <b>{config.max_input_size_mb} MB</b>\n"
            f"Выход: <b>{config.max_output_size_mb} MB</b>\n"
            f"Очередь: <b>{config.max_concurrent_jobs}</b>\n"
            f"Временные файлы живут: <b>{config.temp_ttl_minutes} мин.</b>"
        )

    @router.message(Command("whoami"))
    async def whoami(message: Message) -> None:
        user = message.from_user
        if not user:
            return
        set_current_language(access.get_language(user.id))
        await _answer(
            message,
            f"user_id: <code>{user.id}</code>\n"
            f"username: @{html_escape(user.username) if user.username else 'none'}"
        )

    @router.message(Command("cancel"))
    async def cancel(message: Message, state: FSMContext) -> None:
        if not await _ensure_message_access(message, access):
            return
        await state.clear()
        session = sessions.get(message.from_user.id if message.from_user else None)
        if session:
            await _answer(message, "Ок, текущий ввод отменён.", reply_markup=operations_keyboard(session))
        else:
            await _answer(message, "Ок, текущий ввод отменён.")

    @router.message(Command("clear"))
    async def clear(message: Message, state: FSMContext) -> None:
        if not await _ensure_message_access(message, access):
            return
        await state.clear()
        cleared = sessions.clear(message.from_user.id if message.from_user else None)
        await _answer(message, "Обработка завершена." if cleared else "Активного файла нет.")

    @router.message(F.audio | F.voice | F.video | F.document)
    async def receive_media(message: Message, state: FSMContext, bot: Bot) -> None:
        if not await _ensure_message_access(message, access):
            return
        user = message.from_user
        if not user:
            return

        incoming = extract_incoming_media(message)
        if not incoming:
            await _answer(message, "Пока принимаю только аудио, voice, видео и audio/video документы.")
            return

        if incoming.file_size and incoming.file_size > config.max_input_bytes:
            await _answer(
                message,
                f"Файл слишком большой: <b>{format_bytes(incoming.file_size)}</b>.\n"
                f"Текущий лимит входа: <b>{config.max_input_size_mb} MB</b>."
            )
            return

        current_state = await state.get_state()
        if current_state in {
            EditState.waiting_merge_files.state,
            EditState.waiting_voice_tag.state,
            EditState.waiting_background_music.state,
        }:
            session = await _require_session(message, sessions, user_id=user.id)
            if not session:
                await state.clear()
                return
            if incoming.kind != "audio":
                await _answer(message, "Для этой операции отправьте аудио- или voice-файл.")
                return

            if current_state == EditState.waiting_merge_files.state:
                data = await state.get_data()
                tracks = data.get("merge_tracks", [str(session.path)])
                if len(tracks) >= 20:
                    await _answer(message, "Для объединения можно добавить не более 20 аудиофайлов.")
                    return
                try:
                    destination = await _download_auxiliary_media(
                        bot, session, incoming, config, "merge"
                    )
                except (TelegramAPIError, TelegramNetworkError, OSError, MediaProcessingError) as exc:
                    logger.exception("Failed to download audio for merging")
                    await _answer(message, f"Не удалось скачать файл:\n<code>{html_escape(exc)}</code>")
                    return
                tracks.append(str(destination))
                await state.update_data(merge_tracks=tracks)
                await _answer(
                    message,
                    f"Добавлен аудиофайл. В списке {len(tracks)} файлов.",
                    reply_markup=InlineKeyboardMarkup(
                        inline_keyboard=[
                            [
                                InlineKeyboardButton(text="Объединить", callback_data="op:merge_done"),
                                InlineKeyboardButton(text="Отмена", callback_data="op:merge_cancel"),
                            ]
                        ]
                    ),
                )
                return

            if current_state == EditState.waiting_voice_tag.state:
                try:
                    tag_path = await _download_auxiliary_media(
                        bot, session, incoming, config, "voice_tag"
                    )
                except (TelegramAPIError, TelegramNetworkError, OSError, MediaProcessingError) as exc:
                    logger.exception("Failed to download voice tag")
                    await _answer(message, f"Не удалось скачать voice tag:\n<code>{html_escape(exc)}</code>")
                    return
                await state.clear()
                output_name = with_extension(sanitize_stem(session.file_name), ".mp3")

                async def add_tag(current: MediaSession) -> Path:
                    output = sessions.output_path(current, "voice_tag", ".mp3")
                    return await processor.add_voice_tag(current.path, tag_path, output)

                await _process_job(
                    message,
                    config,
                    sessions,
                    processor,
                    "Добавляю voice tag в начало трека",
                    add_tag,
                    output_name,
                    kind="audio",
                    title=session.title,
                    artist=session.artist,
                    album=session.album,
                    user_id=user.id,
                )
                return

            data = await state.get_data()
            source_path = Path(data.get("background_source_path", str(session.path)))
            try:
                background_path = await _download_auxiliary_media(
                    bot, session, incoming, config, "background"
                )
            except (TelegramAPIError, TelegramNetworkError, OSError, MediaProcessingError) as exc:
                logger.exception("Failed to download background music")
                await _answer(message, f"Не удалось скачать фоновую музыку:\n<code>{html_escape(exc)}</code>")
                return
            await state.clear()
            await _apply_background_mix(
                message,
                sessions,
                processor,
                session,
                source_path,
                background_path,
                20,
                user.id,
            )
            return

        await state.clear()
        work_dir, destination = sessions.create_download_path(user.id, incoming.file_name)
        await _answer(message, "Скачиваю файл...")

        try:
            telegram_file = await bot.get_file(incoming.file_id)
            await bot.download_file(telegram_file.file_path, destination=destination)
        except (TelegramAPIError, TelegramNetworkError) as exc:
            logger.exception("Failed to download Telegram file")
            sessions.discard_work_dir(work_dir)
            await _answer(
                message,
                "Не смог скачать файл из Telegram. Если файл больше 20 MB, нужен локальный Telegram Bot API server.\n"
                f"<code>{html_escape(exc)}</code>"
            )
            return

        if destination.stat().st_size > config.max_input_bytes:
            await _answer(
                message,
                f"Файл скачался, но превышает лимит: <b>{format_bytes(destination.stat().st_size)}</b>."
            )
            sessions.discard_work_dir(work_dir)
            return

        session = sessions.put(
            user_id=user.id,
            chat_id=message.chat.id,
            kind=incoming.kind,
            work_dir=work_dir,
            path=destination,
            file_name=incoming.file_name,
            mime_type=incoming.mime_type,
            title=incoming.title,
            artist=incoming.artist,
        )
        cover_path = await _load_initial_cover(bot, processor, incoming.thumbnail_file_id, session)
        if cover_path:
            sessions.set_cover(user.id, cover_path)

        await _answer(message, f"Файл принят: <b>{html_escape(session.file_name)}</b>.")

        if session.kind == "video":
            if processor.semaphore.locked():
                await _answer(message, "Сервер сейчас занят другой обработкой. Поставил извлечение аудио в очередь.")
            async with processor.semaphore:
                await message.bot.send_chat_action(message.chat.id, ChatAction.TYPING)
                await _answer(message, "Это видео. Сразу извлекаю аудиодорожку в MP3...")
                try:
                    output = sessions.output_path(session, "audio", ".mp3")
                    output_path = await processor.extract_audio(session.path, output, "mp3")
                    output_path = await _embed_session_cover(processor, session, output_path)
                except MediaProcessingError as exc:
                    await _answer(message, f"Не получилось извлечь аудио:\n<code>{html_escape(exc)}</code>")
                    return

            output_name = with_extension(sanitize_stem(session.file_name), ".mp3")
            updated = sessions.replace_current(
                user_id=user.id,
                path=output_path,
                file_name=output_name,
                kind="audio",
                mime_type=None,
                title=Path(session.file_name).stem,
                artist=None,
                album=None,
                cover_path=session.cover_path,
            )
            if updated:
                await _answer(message, "Аудиодорожка готова. Теперь можно работать с ней как с обычным аудио.")
                await _show_session_card(message, updated, processor)
            return

        await _show_session_card(message, session, processor)

    @router.callback_query(F.data.startswith("op:"))
    async def operation(callback: CallbackQuery, state: FSMContext) -> None:
        if not await _ensure_callback_access(callback, access):
            return
        if not callback.message:
            return

        user_id = callback.from_user.id
        session = sessions.get(user_id)
        if not session:
            await callback.answer(tr("Сначала пришли файл"), show_alert=True)
            return

        op = callback.data.split(":", maxsplit=1)[1]
        await callback.answer()

        if op.startswith("silence:"):
            if session.kind != "audio":
                await _answer(callback.message, "Добавлять тишину можно только к аудиофайлу.")
                return
            try:
                duration_seconds = int(op.split(":", maxsplit=1)[1])
            except ValueError:
                await _answer(callback.message, "Проверьте значение.")
                return
            if duration_seconds not in {2, 3}:
                await _answer(callback.message, "Проверьте значение.")
                return

            async def silence_job(current: MediaSession) -> Path:
                output = sessions.output_path(current, f"silence_{duration_seconds}s", ".mp3")
                return await processor.add_silence(current.path, output, duration_seconds)

            output_name = with_extension(
                f"{sanitize_stem(session.file_name)}_silence_{duration_seconds}s",
                ".mp3",
            )
            await _process_job(
                callback.message,
                config,
                sessions,
                processor,
                f"Добавляю тишину в начало и конец ({duration_seconds} с)",
                silence_job,
                output_name,
                kind="audio",
                title=session.title,
                artist=session.artist,
                album=session.album,
                user_id=user_id,
            )
            return

        if op == "merge":
            if session.kind != "audio":
                await _answer(callback.message, "Для объединения сначала отправьте аудиофайл.")
                return
            await state.set_state(EditState.waiting_merge_files)
            await state.update_data(merge_tracks=[str(session.path)])
            await _answer(
                callback.message,
                "Текущий трек будет первым. Отправьте остальные треки по порядку, "
                "затем нажмите «Объединить». /cancel — отмена."
            )
            return

        if op == "merge_cancel":
            await state.clear()
            await _answer(callback.message, "Объединение отменено.")
            return

        if op == "merge_done":
            data = await state.get_data()
            track_values = data.get("merge_tracks", [])
            tracks = [Path(value) for value in track_values if isinstance(value, str)]
            tracks = [track for track in tracks if track.is_file() and track.parent == session.work_dir]
            if len(tracks) < 2:
                await _answer(callback.message, "Отправьте ещё хотя бы один аудиофайл для объединения.")
                return
            await state.clear()

            async def merge_job(current: MediaSession) -> Path:
                output = sessions.output_path(current, "merged", ".mp3")
                return await processor.merge_audio(tracks, output)

            output_name = with_extension(sanitize_stem(session.file_name) + "_merged", ".mp3")
            await _process_job(
                callback.message,
                config,
                sessions,
                processor,
                f"Объединяю аудиофайлы ({len(tracks)} шт.)",
                merge_job,
                output_name,
                kind="audio",
                user_id=user_id,
            )
            return

        if op == "tag":
            if session.kind != "audio":
                await _answer(callback.message, "Voice tag можно добавить только к аудиофайлу.")
                return
            await state.set_state(EditState.waiting_voice_tag)
            await _answer(callback.message, "Отправьте voice- или аудиофайл, который нужно добавить в начало трека.")
            return

        if op == "background":
            if session.kind != "audio":
                await _answer(callback.message, "Фоновую музыку можно добавить только к аудиофайлу.")
                return
            source_path = session.background_source_path or session.path
            await state.set_state(EditState.waiting_background_music)
            await state.update_data(background_source_path=str(source_path))
            await _answer(
                callback.message,
                "Отправьте аудио для фона. Оно будет повторяться до конца основного трека."
            )
            return

        if op.startswith("bgvol:"):
            if not session.background_source_path or not session.background_music_path:
                await _answer(callback.message, "Сначала добавьте фоновую музыку.")
                return
            action = op.split(":", maxsplit=1)[1]
            if action == "set":
                await state.set_state(EditState.waiting_background_volume)
                await _answer(callback.message, "Отправьте новую громкость в процентах от 0 до 100.")
                return
            try:
                change = int(action)
            except ValueError:
                await _answer(callback.message, "Некорректное управление громкостью.")
                return
            volume_percent = max(0, min(100, session.background_volume_percent + change))
            await state.clear()
            await _apply_background_mix(
                callback.message,
                sessions,
                processor,
                session,
                session.background_source_path,
                session.background_music_path,
                volume_percent,
                user_id,
            )
            return

        if op == "finish":
            sessions.clear(user_id)
            await state.clear()
            await _answer(callback.message, "Обработка завершена. Пришли следующий файл.")
            return

        if op == "title":
            if session.kind != "audio":
                await _answer(callback.message, "Название трека меняю только для аудио.")
                return
            await state.set_state(EditState.waiting_title)
            await _answer(callback.message, "Напиши новое название трека.")
            return

        if op == "artist":
            if session.kind != "audio":
                await _answer(callback.message, "Исполнителя меняю только для аудио.")
                return
            await state.set_state(EditState.waiting_artist)
            await _answer(callback.message, "Напиши нового исполнителя.")
            return

        if op == "album":
            if session.kind != "audio":
                await _answer(callback.message, "Альбом меняю только для аудио.")
                return
            await state.set_state(EditState.waiting_album)
            await _answer(callback.message, "Напиши название альбома.")
            return

        if op == "cover":
            if session.kind != "audio":
                await _answer(callback.message, "Аватарку меняю только для аудио.")
                return
            await state.set_state(EditState.waiting_cover)
            await _answer(callback.message, "Пришли фото, которое нужно поставить как аватарку аудио.")
            return

        if op == "trim":
            await state.set_state(EditState.waiting_trim)
            await _answer(
                callback.message,
                "Пришли интервал в формате <code>00:10-01:25</code>.\n"
                "Можно проще: <code>10-85</code>, это секунды."
            )
            return

        if op == "get":
            await _send_result(callback.message, session, config)
            return

        if op.startswith("convert:"):
            if session.kind != "audio":
                await _answer(callback.message, "Конвертацию формата делаю только для аудио.")
                return
            target_format = op.split(":", maxsplit=1)[1]

            async def job(current: MediaSession) -> Path:
                output = sessions.output_path(current, target_format, f".{target_format}")
                return await processor.convert_audio(current.path, output, target_format)

            output_name = with_extension(sanitize_stem(session.file_name), f".{target_format}")
            await _process_job(
                callback.message,
                config,
                sessions,
                processor,
                f"Конвертирую в {target_format.upper()}",
                job,
                output_name,
                kind="audio",
                title=session.title,
                artist=session.artist,
                album=session.album,
                user_id=callback.from_user.id,
            )
            return

        if op.startswith("extract:"):
            if session.kind != "video":
                await _answer(callback.message, "Аудиодорожку извлекаю только из видео.")
                return
            target_format = op.split(":", maxsplit=1)[1]

            async def job(current: MediaSession) -> Path:
                output = sessions.output_path(current, "audio", f".{target_format}")
                return await processor.extract_audio(current.path, output, target_format)

            output_name = with_extension(sanitize_stem(session.file_name), f".{target_format}")
            await _process_job(
                callback.message,
                config,
                sessions,
                processor,
                f"Извлекаю аудио в {target_format.upper()}",
                job,
                output_name,
                kind="audio",
                title=Path(session.file_name).stem,
                user_id=callback.from_user.id,
            )
            return

        if op == "info":
            await _show_session_card(callback.message, session, processor, technical=True)
            return

    @router.message(EditState.waiting_title)
    async def set_title(message: Message, state: FSMContext) -> None:
        if not await _ensure_message_access(message, access):
            return
        if not message.text:
            await _answer(message, "Пришли название текстом.")
            return
        session = await _require_session(message, sessions)
        if not session:
            return
        await state.clear()
        new_title = message.text.strip()
        output_name = session.file_name

        async def job(current: MediaSession) -> Path:
            output = sessions.output_path(current, "title")
            return await processor.write_metadata(
                current.path,
                output,
                title=new_title,
                artist=current.artist,
                album=current.album,
            )

        await _process_job(
            message,
            config,
            sessions,
            processor,
            "Обновляю название трека",
            job,
            output_name,
            kind="audio",
            title=new_title,
            artist=session.artist,
            album=session.album,
            preserve_background_mix=True,
        )

    @router.message(EditState.waiting_artist)
    async def set_artist(message: Message, state: FSMContext) -> None:
        if not await _ensure_message_access(message, access):
            return
        if not message.text:
            await _answer(message, "Пришли исполнителя текстом.")
            return
        session = await _require_session(message, sessions)
        if not session:
            return
        await state.clear()
        new_artist = message.text.strip()
        output_name = session.file_name

        async def job(current: MediaSession) -> Path:
            output = sessions.output_path(current, "artist")
            return await processor.write_metadata(
                current.path,
                output,
                title=current.title,
                artist=new_artist,
                album=current.album,
            )

        await _process_job(
            message,
            config,
            sessions,
            processor,
            "Обновляю исполнителя",
            job,
            output_name,
            kind="audio",
            title=session.title,
            artist=new_artist,
            album=session.album,
            preserve_background_mix=True,
        )

    @router.message(EditState.waiting_album)
    async def set_album(message: Message, state: FSMContext) -> None:
        if not await _ensure_message_access(message, access):
            return
        if not message.text:
            await _answer(message, "Пришли название альбома текстом.")
            return
        session = await _require_session(message, sessions)
        if not session:
            return
        await state.clear()
        new_album = message.text.strip()
        output_name = session.file_name

        async def job(current: MediaSession) -> Path:
            output = sessions.output_path(current, "album")
            return await processor.write_metadata(
                current.path,
                output,
                title=current.title,
                artist=current.artist,
                album=new_album,
            )

        await _process_job(
            message,
            config,
            sessions,
            processor,
            "Обновляю альбом",
            job,
            output_name,
            kind="audio",
            title=session.title,
            artist=session.artist,
            album=new_album,
            preserve_background_mix=True,
        )

    @router.message(EditState.waiting_cover, F.photo)
    async def set_cover(message: Message, state: FSMContext, bot: Bot) -> None:
        if not await _ensure_message_access(message, access):
            return
        session = await _require_session(message, sessions)
        if not session or not message.from_user:
            return
        if session.kind != "audio":
            await state.clear()
            await _answer(message, "Аватарку можно поставить только для аудио.")
            return

        await state.clear()
        raw_cover = session.work_dir / f"cover_raw_{message.message_id}.jpg"
        prepared_cover = session.work_dir / f"cover_{message.message_id}.jpg"
        photo = message.photo[-1]

        if processor.semaphore.locked():
            await _answer(message, "Сервер сейчас занят другой обработкой. Поставил аватарку в очередь.")

        async with processor.semaphore:
            await message.bot.send_chat_action(message.chat.id, ChatAction.TYPING)
            await _answer(message, "Готовлю аватарку...")
            try:
                await _download_telegram_file(bot, photo.file_id, raw_cover)
                await processor.prepare_cover(raw_cover, prepared_cover)
                sessions.set_cover(message.from_user.id, prepared_cover)

                if processor.supports_cover(session.path):
                    output = sessions.output_path(session, "cover", session.path.suffix)
                    output_path = await processor.embed_cover(session.path, prepared_cover, output)
                    sessions.replace_current(
                        user_id=message.from_user.id,
                        path=output_path,
                        file_name=session.file_name,
                        kind=session.kind,
                        mime_type=session.mime_type,
                        title=session.title,
                        artist=session.artist,
                        album=session.album,
                        cover_path=prepared_cover,
                        background_source_path=session.background_source_path,
                        background_music_path=session.background_music_path,
                        background_volume_percent=session.background_volume_percent,
                    )
            except (MediaProcessingError, TelegramAPIError, TelegramNetworkError) as exc:
                await _answer(message, f"Не получилось поставить аватарку:\n<code>{html_escape(exc)}</code>")
                return

        updated = sessions.get(message.from_user.id)
        if updated and processor.supports_cover(updated.path):
            await _answer(message, "Аватарка обновлена.")
            await _show_session_card(message, updated, processor)
        elif updated:
            await _answer(
                message,
                "Аватарка сохранена. Текущий формат может не хранить обложку, "
                "но она встроится после конвертации в MP3 или M4A."
            )
            await _show_session_card(message, updated, processor)

    @router.message(EditState.waiting_cover)
    async def set_cover_wrong_message(message: Message) -> None:
        if not await _ensure_message_access(message, access):
            return
        await _answer(message, "Пришли именно фото для аватарки или нажми /cancel.")

    @router.message(EditState.waiting_trim)
    async def trim(message: Message, state: FSMContext) -> None:
        if not await _ensure_message_access(message, access):
            return
        if not message.text:
            await _answer(message, "Пришли интервал текстом, например 00:10-01:25.")
            return
        session = await _require_session(message, sessions)
        if not session:
            return
        try:
            start, end = parse_interval(message.text)
        except (TypeError, ValueError):
            await _answer(message, "Не понял интервал. Пример: <code>00:10-01:25</code> или <code>10-85</code>.")
            return

        await state.clear()
        output_name = session.file_name

        async def job(current: MediaSession) -> Path:
            output = sessions.output_path(current, "trim")
            return await processor.trim(
                current.path,
                output,
                start,
                end,
                allow_audio_fallback=current.kind == "audio",
            )

        await _process_job(
            message,
            config,
            sessions,
            processor,
            "Обрезаю",
            job,
            output_name,
            kind=session.kind,
            title=session.title,
            artist=session.artist,
            album=session.album,
        )

    @router.message(EditState.waiting_background_volume)
    async def set_background_volume(message: Message, state: FSMContext) -> None:
        if not await _ensure_message_access(message, access):
            return
        if not message.text:
            await _answer(message, "Отправьте новую громкость в процентах от 0 до 100.")
            return
        try:
            volume_percent = int(message.text.strip())
        except ValueError:
            await _answer(message, "Введите целое число, например 25.")
            return
        if not 0 <= volume_percent <= 100:
            await _answer(message, "Громкость должна быть от 0 до 100%.")
            return

        session = await _require_session(message, sessions)
        if not session:
            return
        source_path = session.background_source_path
        background_path = session.background_music_path
        if not source_path or not background_path:
            await state.clear()
            await _answer(message, "Сначала добавьте фоновую музыку.")
            return
        await state.clear()
        await _apply_background_mix(
            message,
            sessions,
            processor,
            session,
            source_path,
            background_path,
            volume_percent,
            session.user_id,
        )

    @router.message(EditState.waiting_merge_files)
    async def merge_waiting_text(message: Message) -> None:
        if not await _ensure_message_access(message, access):
            return
        await _answer(message, "Отправьте аудиофайл, чтобы добавить его в список.")

    @router.message(EditState.waiting_voice_tag)
    async def voice_tag_waiting_text(message: Message) -> None:
        if not await _ensure_message_access(message, access):
            return
        await _answer(message, "Отправьте аудио- или voice-файл для voice tag.")

    @router.message(EditState.waiting_background_music)
    async def background_waiting_text(message: Message) -> None:
        if not await _ensure_message_access(message, access):
            return
        await _answer(message, "Отправьте аудиофайл для фоновой музыки.")

    @router.message()
    async def fallback(message: Message) -> None:
        if not await _ensure_message_access(message, access):
            return
        session = sessions.get(message.from_user.id if message.from_user else None)
        if session:
            await _answer(message, "Выбери действие кнопкой ниже.", reply_markup=operations_keyboard(session))
        else:
            await _answer(message, "Пришли аудио, voice, видео или audio/video документ.")

    return router
