from __future__ import annotations

import logging
from pathlib import Path

from aiogram import Bot, F, Router
from aiogram.enums import ChatAction
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest, TelegramNetworkError
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, FSInputFile, Message

from app.access import AccessStore
from app.config import AppConfig
from app.keyboards import operations_keyboard
from app.media import (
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
    waiting_rename = State()
    waiting_title = State()
    waiting_artist = State()
    waiting_album = State()
    waiting_trim = State()


def _start_payload(message: Message) -> str | None:
    if not message.text:
        return None
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        return None
    return parts[1].strip() or None


def _welcome_text(config: AppConfig) -> str:
    return (
        "Готов работать с аудио и видео.\n\n"
        "Пришли аудио, voice, видео или медиа-файл документом. "
        "Я смогу переименовать файл, изменить title/artist/album, обрезать аудио "
        "и извлечь MP3 из видео.\n\n"
        f"Лимиты сейчас: вход до <b>{config.max_input_size_mb} MB</b>, "
        f"выход до <b>{config.max_output_size_mb} MB</b>, "
        f"параллельных обработок: <b>{config.max_concurrent_jobs}</b>."
    )


async def _deny_message(message: Message) -> None:
    await message.answer(
        "Это приватный бот. Открой его по пригласительной ссылке или попроси владельца добавить твой user_id."
    )


async def _ensure_message_access(message: Message, access: AccessStore) -> bool:
    user = message.from_user
    if user and access.is_authorized(user.id):
        return True
    await _deny_message(message)
    return False


async def _ensure_callback_access(callback: CallbackQuery, access: AccessStore) -> bool:
    user = callback.from_user
    if user and access.is_authorized(user.id):
        return True
    await callback.answer("Нет доступа", show_alert=True)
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
        await message.answer("Сначала пришли аудио или видео файл.")
        return None
    if not session.path.exists():
        sessions.clear(user_id)
        await message.answer("Временный файл уже очищен. Пришли его заново.")
        return None
    return session


def _new_named_path(session: MediaSession, raw_name: str) -> Path:
    requested = sanitize_filename(raw_name, fallback=session.file_name)
    if not Path(requested).suffix:
        requested = with_extension(requested, session.path.suffix or ".bin")
    return session.work_dir / requested


def _looks_like_audio_player_file(path: Path) -> bool:
    return path.suffix.lower() in {".mp3", ".m4a"}


async def _send_result(message: Message, session: MediaSession, config: AppConfig) -> None:
    size = session.size
    if size > config.max_output_bytes:
        await message.answer(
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

    await message.answer(
        f"Готово: <b>{html_escape(session.file_name)}</b> ({format_bytes(size)}).\n"
        "Можно применить ещё одну операцию к этому файлу.",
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
) -> None:
    if user_id is None:
        user_id = message.from_user.id if message.from_user else None
    session = await _require_session(message, sessions, user_id=user_id)
    if not session or user_id is None:
        return

    if processor.semaphore.locked():
        await message.answer("Сервер сейчас занят другой обработкой. Я поставил задачу в очередь.")

    async with processor.semaphore:
        await message.bot.send_chat_action(message.chat.id, ChatAction.TYPING)
        await message.answer(f"{label}...")
        try:
            output_path = await job(session)
        except MediaProcessingError as exc:
            await message.answer(f"Не получилось обработать файл:\n<code>{html_escape(exc)}</code>")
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
        )
        if updated:
            await _send_result(message, updated, config)


def _format_probe(probe: dict, session: MediaSession) -> str:
    fmt = probe.get("format", {})
    streams = probe.get("streams", [])
    duration = None
    if fmt.get("duration"):
        try:
            duration = float(fmt["duration"])
        except (TypeError, ValueError):
            duration = None

    lines = [
        f"Файл: <b>{html_escape(session.file_name)}</b>",
        f"Размер: <b>{format_bytes(session.size)}</b>",
        f"Длительность: <b>{format_duration(duration)}</b>",
    ]
    if fmt.get("format_long_name"):
        lines.append(f"Контейнер: <b>{html_escape(fmt['format_long_name'])}</b>")
    if fmt.get("bit_rate"):
        try:
            lines.append(f"Битрейт: <b>{int(fmt['bit_rate']) // 1000} kbps</b>")
        except (TypeError, ValueError):
            pass

    for stream in streams:
        codec_type = stream.get("codec_type")
        codec = stream.get("codec_name") or "unknown"
        if codec_type == "audio":
            rate = stream.get("sample_rate")
            channels = stream.get("channels")
            detail = f"аудио: {codec}"
            if rate:
                detail += f", {rate} Hz"
            if channels:
                detail += f", {channels} ch"
            lines.append(html_escape(detail))
        elif codec_type == "video":
            width = stream.get("width")
            height = stream.get("height")
            detail = f"видео: {codec}"
            if width and height:
                detail += f", {width}x{height}"
            lines.append(html_escape(detail))

    tags = fmt.get("tags") or {}
    for key in ("title", "artist", "album"):
        if tags.get(key):
            lines.append(f"{key}: <b>{html_escape(tags[key])}</b>")
    return "\n".join(lines)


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

        if access.is_authorized(user.id):
            await message.answer(_welcome_text(config))
            return

        payload = _start_payload(message)
        if config.access_mode == "invite" and payload and payload == config.invite_code:
            access.authorize(user.id, user.username, user.full_name)
            await message.answer("Доступ открыт.\n\n" + _welcome_text(config))
            return

        if config.access_mode == "open":
            await message.answer(_welcome_text(config))
            return

        await _deny_message(message)

    @router.message(Command("help"))
    async def help_command(message: Message) -> None:
        if not await _ensure_message_access(message, access):
            return
        await message.answer(_welcome_text(config))

    @router.message(Command("limits"))
    async def limits(message: Message) -> None:
        if not await _ensure_message_access(message, access):
            return
        await message.answer(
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
        await message.answer(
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
            await message.answer("Ок, текущий ввод отменён.", reply_markup=operations_keyboard(session))
        else:
            await message.answer("Ок, текущий ввод отменён.")

    @router.message(Command("clear"))
    async def clear(message: Message, state: FSMContext) -> None:
        if not await _ensure_message_access(message, access):
            return
        await state.clear()
        cleared = sessions.clear(message.from_user.id if message.from_user else None)
        await message.answer("Файл очищен." if cleared else "Активного файла нет.")

    @router.message(F.audio | F.voice | F.video | F.document)
    async def receive_media(message: Message, state: FSMContext, bot: Bot) -> None:
        if not await _ensure_message_access(message, access):
            return
        user = message.from_user
        if not user:
            return

        incoming = extract_incoming_media(message)
        if not incoming:
            await message.answer("Пока принимаю только аудио, voice, видео и audio/video документы.")
            return

        if incoming.file_size and incoming.file_size > config.max_input_bytes:
            await message.answer(
                f"Файл слишком большой: <b>{format_bytes(incoming.file_size)}</b>.\n"
                f"Текущий лимит входа: <b>{config.max_input_size_mb} MB</b>."
            )
            return

        await state.clear()
        work_dir, destination = sessions.create_download_path(user.id, incoming.file_name)
        await message.answer("Скачиваю файл...")

        try:
            telegram_file = await bot.get_file(incoming.file_id)
            await bot.download_file(telegram_file.file_path, destination=destination)
        except (TelegramAPIError, TelegramNetworkError) as exc:
            logger.exception("Failed to download Telegram file")
            sessions.discard_work_dir(work_dir)
            await message.answer(
                "Не смог скачать файл из Telegram. Если файл больше 20 MB, нужен локальный Telegram Bot API server.\n"
                f"<code>{html_escape(exc)}</code>"
            )
            return

        if destination.stat().st_size > config.max_input_bytes:
            await message.answer(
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
        await message.answer(
            f"Файл принят: <b>{html_escape(session.file_name)}</b> ({format_bytes(session.size)}).\n"
            "Что делаем?",
            reply_markup=operations_keyboard(session),
        )

    @router.callback_query(F.data.startswith("op:"))
    async def operation(callback: CallbackQuery, state: FSMContext) -> None:
        if not await _ensure_callback_access(callback, access):
            return
        if not callback.message:
            return

        user_id = callback.from_user.id
        session = sessions.get(user_id)
        if not session:
            await callback.answer("Сначала пришли файл", show_alert=True)
            return

        op = callback.data.split(":", maxsplit=1)[1]
        await callback.answer()

        if op == "clear":
            sessions.clear(user_id)
            await state.clear()
            await callback.message.answer("Файл очищен. Пришли следующий.")
            return

        if op == "rename":
            await state.set_state(EditState.waiting_rename)
            await callback.message.answer("Напиши новое имя файла. Расширение можно не указывать.")
            return

        if op == "title":
            if session.kind != "audio":
                await callback.message.answer("Название трека меняю только для аудио.")
                return
            await state.set_state(EditState.waiting_title)
            await callback.message.answer("Напиши новое название трека.")
            return

        if op == "artist":
            if session.kind != "audio":
                await callback.message.answer("Исполнителя меняю только для аудио.")
                return
            await state.set_state(EditState.waiting_artist)
            await callback.message.answer("Напиши нового исполнителя.")
            return

        if op == "album":
            if session.kind != "audio":
                await callback.message.answer("Альбом меняю только для аудио.")
                return
            await state.set_state(EditState.waiting_album)
            await callback.message.answer("Напиши название альбома.")
            return

        if op == "trim":
            await state.set_state(EditState.waiting_trim)
            await callback.message.answer(
                "Пришли интервал в формате <code>00:10-01:25</code>.\n"
                "Можно проще: <code>10-85</code>, это секунды."
            )
            return

        if op == "mp3":
            if session.kind != "audio":
                await callback.message.answer("В MP3 конвертирую только аудио. Для видео выбери извлечение аудио.")
                return

            async def job(current: MediaSession) -> Path:
                output = sessions.output_path(current, "mp3", ".mp3")
                return await processor.convert_to_mp3(current.path, output)

            output_name = with_extension(sanitize_stem(session.file_name), ".mp3")
            await _process_job(
                callback.message,
                config,
                sessions,
                processor,
                "Конвертирую в MP3",
                job,
                output_name,
                kind="audio",
                title=session.title,
                artist=session.artist,
                album=session.album,
                user_id=callback.from_user.id,
            )
            return

        if op == "extract":
            if session.kind != "video":
                await callback.message.answer("Аудиодорожку извлекаю только из видео.")
                return

            async def job(current: MediaSession) -> Path:
                output = sessions.output_path(current, "audio", ".mp3")
                return await processor.extract_audio_mp3(current.path, output)

            output_name = with_extension(sanitize_stem(session.file_name), ".mp3")
            await _process_job(
                callback.message,
                config,
                sessions,
                processor,
                "Извлекаю аудио в MP3",
                job,
                output_name,
                kind="audio",
                title=Path(session.file_name).stem,
                user_id=callback.from_user.id,
            )
            return

        if op == "info":
            async with processor.semaphore:
                try:
                    probe = await processor.probe(session.path)
                except MediaProcessingError as exc:
                    await callback.message.answer(f"Не смог прочитать файл:\n<code>{html_escape(exc)}</code>")
                    return
            await callback.message.answer(_format_probe(probe, session), reply_markup=operations_keyboard(session))
            return

    @router.message(EditState.waiting_rename)
    async def rename_file(message: Message, state: FSMContext) -> None:
        if not await _ensure_message_access(message, access):
            return
        if not message.text:
            await message.answer("Пришли новое имя текстом.")
            return
        session = await _require_session(message, sessions)
        if not session:
            return
        await state.clear()
        output = _new_named_path(session, message.text)
        output_name = output.name
        if output.resolve() == session.path.resolve():
            await message.answer("Имя уже такое.", reply_markup=operations_keyboard(session))
            return

        async def job(current: MediaSession) -> Path:
            return await processor.copy_with_name(current.path, output)

        await _process_job(
            message,
            config,
            sessions,
            processor,
            "Переименовываю",
            job,
            output_name,
            kind=session.kind,
            title=session.title,
            artist=session.artist,
            album=session.album,
        )

    @router.message(EditState.waiting_title)
    async def set_title(message: Message, state: FSMContext) -> None:
        if not await _ensure_message_access(message, access):
            return
        if not message.text:
            await message.answer("Пришли название текстом.")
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
        )

    @router.message(EditState.waiting_artist)
    async def set_artist(message: Message, state: FSMContext) -> None:
        if not await _ensure_message_access(message, access):
            return
        if not message.text:
            await message.answer("Пришли исполнителя текстом.")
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
        )

    @router.message(EditState.waiting_album)
    async def set_album(message: Message, state: FSMContext) -> None:
        if not await _ensure_message_access(message, access):
            return
        if not message.text:
            await message.answer("Пришли название альбома текстом.")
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
        )

    @router.message(EditState.waiting_trim)
    async def trim(message: Message, state: FSMContext) -> None:
        if not await _ensure_message_access(message, access):
            return
        if not message.text:
            await message.answer("Пришли интервал текстом, например 00:10-01:25.")
            return
        session = await _require_session(message, sessions)
        if not session:
            return
        try:
            start, end = parse_interval(message.text)
        except (TypeError, ValueError):
            await message.answer("Не понял интервал. Пример: <code>00:10-01:25</code> или <code>10-85</code>.")
            return

        await state.clear()
        output_name = session.file_name

        async def job(current: MediaSession) -> Path:
            output = sessions.output_path(current, "trim")
            return await processor.trim(current.path, output, start, end)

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

    @router.message()
    async def fallback(message: Message) -> None:
        if not await _ensure_message_access(message, access):
            return
        session = sessions.get(message.from_user.id if message.from_user else None)
        if session:
            await message.answer("Выбери действие кнопкой ниже.", reply_markup=operations_keyboard(session))
        else:
            await message.answer("Пришли аудио, voice, видео или audio/video документ.")

    return router
