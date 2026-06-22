from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.storage import MediaSession


def operations_keyboard(session: MediaSession) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [InlineKeyboardButton(text="Информация", callback_data="op:info")],
    ]

    if session.kind == "audio":
        rows.extend(
            [
                [
                    InlineKeyboardButton(text="Название трека", callback_data="op:title"),
                    InlineKeyboardButton(text="Исполнитель", callback_data="op:artist"),
                ],
                [
                    InlineKeyboardButton(text="Альбом", callback_data="op:album"),
                    InlineKeyboardButton(text="Аватарка", callback_data="op:cover"),
                ],
            ]
        )

    rows.append([InlineKeyboardButton(text="Обрезать", callback_data="op:trim")])

    if session.kind == "audio":
        rows.append(
            [
                InlineKeyboardButton(text="MP3", callback_data="op:convert:mp3"),
                InlineKeyboardButton(text="M4A", callback_data="op:convert:m4a"),
                InlineKeyboardButton(text="WAV", callback_data="op:convert:wav"),
            ]
        )

    if session.kind == "video":
        rows.append(
            [
                InlineKeyboardButton(text="MP3", callback_data="op:extract:mp3"),
                InlineKeyboardButton(text="M4A", callback_data="op:extract:m4a"),
                InlineKeyboardButton(text="WAV", callback_data="op:extract:wav"),
            ]
        )

    rows.append([InlineKeyboardButton(text="Получить файл", callback_data="op:get")])
    rows.append([InlineKeyboardButton(text="Завершить обработку", callback_data="op:finish")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
