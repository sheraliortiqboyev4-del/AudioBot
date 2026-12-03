from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.i18n import tr
from app.storage import MediaSession


def language_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="O‘zbekcha 🇺🇿", callback_data="lang:uz"),
                InlineKeyboardButton(text="Русский 🇷🇺", callback_data="lang:ru"),
            ]
        ]
    )


def operations_keyboard(session: MediaSession) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [InlineKeyboardButton(text=tr("Информация"), callback_data="op:info")],
    ]

    if session.kind == "audio":
        rows.extend(
            [
                [
                    InlineKeyboardButton(text=tr("Название трека"), callback_data="op:title"),
                    InlineKeyboardButton(text=tr("Исполнитель"), callback_data="op:artist"),
                ],
                [
                    InlineKeyboardButton(text=tr("Альбом"), callback_data="op:album"),
                    InlineKeyboardButton(text=tr("Аватарка"), callback_data="op:cover"),
                ],
                [
                    InlineKeyboardButton(text=tr("Объединить аудио"), callback_data="op:merge"),
                    InlineKeyboardButton(text=tr("Добавить voice tag"), callback_data="op:tag"),
                ],
                [InlineKeyboardButton(text=tr("Добавить фоновую музыку"), callback_data="op:background")],
                [
                    InlineKeyboardButton(text=tr("Тишина по 2 секунды"), callback_data="op:silence:2"),
                    InlineKeyboardButton(text=tr("Тишина по 3 секунды"), callback_data="op:silence:3"),
                ],
            ]
        )
        if session.background_music_path:
            rows.append(
                [
                    InlineKeyboardButton(text=tr("Фон −10%"), callback_data="op:bgvol:-10"),
                    InlineKeyboardButton(
                        text=tr(f"Фон: {session.background_volume_percent}%"),
                        callback_data="op:bgvol:set",
                    ),
                    InlineKeyboardButton(text=tr("Фон +10%"), callback_data="op:bgvol:+10"),
                ]
            )

    rows.append([InlineKeyboardButton(text=tr("Обрезать"), callback_data="op:trim")])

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

    rows.append([InlineKeyboardButton(text=tr("Получить файл"), callback_data="op:get")])
    rows.append([InlineKeyboardButton(text=tr("Завершить обработку"), callback_data="op:finish")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
