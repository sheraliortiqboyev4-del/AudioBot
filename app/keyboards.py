from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.storage import MediaSession


def operations_keyboard(session: MediaSession) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [InlineKeyboardButton(text="Информация", callback_data="op:info")],
        [InlineKeyboardButton(text="Переименовать файл", callback_data="op:rename")],
        [InlineKeyboardButton(text="Обрезать", callback_data="op:trim")],
    ]

    if session.kind == "audio":
        rows.extend(
            [
                [
                    InlineKeyboardButton(text="Название трека", callback_data="op:title"),
                    InlineKeyboardButton(text="Исполнитель", callback_data="op:artist"),
                ],
                [InlineKeyboardButton(text="Альбом", callback_data="op:album")],
                [InlineKeyboardButton(text="Конвертировать в MP3", callback_data="op:mp3")],
            ]
        )

    if session.kind == "video":
        rows.append([InlineKeyboardButton(text="Извлечь аудио MP3", callback_data="op:extract")])

    rows.append([InlineKeyboardButton(text="Очистить файл", callback_data="op:clear")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

