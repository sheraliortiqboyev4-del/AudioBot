from __future__ import annotations

import html
import mimetypes
import re
from dataclasses import dataclass
from pathlib import Path

from aiogram.types import Message

AUDIO_EXTENSIONS = {".aac", ".aiff", ".alac", ".flac", ".m4a", ".mp3", ".oga", ".ogg", ".opus", ".wav", ".wma"}
VIDEO_EXTENSIONS = {".avi", ".m4v", ".mkv", ".mov", ".mp4", ".mpeg", ".mpg", ".webm"}


@dataclass(frozen=True)
class IncomingMedia:
    file_id: str
    file_name: str
    file_size: int | None
    mime_type: str | None
    kind: str
    title: str | None = None
    artist: str | None = None
    thumbnail_file_id: str | None = None


def html_escape(value: object) -> str:
    return html.escape(str(value), quote=False)


def sanitize_filename(name: str | None, fallback: str = "file") -> str:
    value = Path(name or fallback).name.strip()
    value = value.replace("/", "_").replace("\\", "_")
    value = re.sub(r"[\x00-\x1f\x7f]", "", value)
    value = re.sub(r"\s+", " ", value).strip(" .")
    if not value:
        value = fallback
    if value in {".", ".."}:
        value = fallback
    return value[:140]


def sanitize_stem(name: str | None, fallback: str = "audio") -> str:
    value = sanitize_filename(name, fallback=fallback)
    stem = Path(value).stem or fallback
    stem = stem.strip(" .")
    return stem[:100] or fallback


def extension_for(name: str | None, mime_type: str | None, fallback: str = ".bin") -> str:
    suffix = Path(name or "").suffix.lower()
    if suffix:
        return suffix
    if mime_type:
        guessed = mimetypes.guess_extension(mime_type.split(";")[0].strip())
        if guessed:
            return guessed
    return fallback


def with_extension(stem: str, ext: str) -> str:
    if not ext.startswith("."):
        ext = "." + ext
    return sanitize_filename(f"{stem}{ext}", fallback=f"file{ext}")


def is_supported_document(file_name: str | None, mime_type: str | None) -> str | None:
    ext = Path(file_name or "").suffix.lower()
    mime = (mime_type or "").lower()
    if ext in AUDIO_EXTENSIONS or mime.startswith("audio/"):
        return "audio"
    if ext in VIDEO_EXTENSIONS or mime.startswith("video/"):
        return "video"
    return None


def extract_incoming_media(message: Message) -> IncomingMedia | None:
    if message.audio:
        audio = message.audio
        thumbnail = getattr(audio, "thumbnail", None)
        ext = extension_for(audio.file_name, audio.mime_type, fallback=".mp3")
        file_name = sanitize_filename(audio.file_name or with_extension(audio.title or "audio", ext))
        return IncomingMedia(
            file_id=audio.file_id,
            file_name=file_name,
            file_size=audio.file_size,
            mime_type=audio.mime_type,
            kind="audio",
            title=audio.title,
            artist=audio.performer,
            thumbnail_file_id=thumbnail.file_id if thumbnail else None,
        )

    if message.voice:
        voice = message.voice
        return IncomingMedia(
            file_id=voice.file_id,
            file_name=f"voice_{message.message_id}.ogg",
            file_size=voice.file_size,
            mime_type=voice.mime_type,
            kind="audio",
        )

    if message.video:
        video = message.video
        thumbnail = getattr(video, "thumbnail", None)
        ext = extension_for(video.file_name, video.mime_type, fallback=".mp4")
        return IncomingMedia(
            file_id=video.file_id,
            file_name=sanitize_filename(video.file_name or f"video_{message.message_id}{ext}"),
            file_size=video.file_size,
            mime_type=video.mime_type,
            kind="video",
            thumbnail_file_id=thumbnail.file_id if thumbnail else None,
        )

    if message.document:
        document = message.document
        thumbnail = getattr(document, "thumbnail", None)
        kind = is_supported_document(document.file_name, document.mime_type)
        if not kind:
            return None
        ext = extension_for(document.file_name, document.mime_type, fallback=".bin")
        return IncomingMedia(
            file_id=document.file_id,
            file_name=sanitize_filename(document.file_name or f"media_{message.message_id}{ext}"),
            file_size=document.file_size,
            mime_type=document.mime_type,
            kind=kind,
            thumbnail_file_id=thumbnail.file_id if thumbnail else None,
        )

    return None


def parse_timecode(value: str) -> float:
    value = value.strip().replace(",", ".")
    if not value:
        raise ValueError("empty timecode")
    if ":" not in value:
        seconds = float(value)
        if seconds < 0:
            raise ValueError("negative timecode")
        return seconds
    parts = value.split(":")
    if len(parts) > 3:
        raise ValueError("too many timecode parts")
    numbers = [float(part) for part in parts]
    if any(part < 0 for part in numbers):
        raise ValueError("negative timecode")
    if len(numbers) == 2:
        minutes, seconds = numbers
        return minutes * 60 + seconds
    hours, minutes, seconds = numbers
    return hours * 3600 + minutes * 60 + seconds


def parse_interval(value: str) -> tuple[float, float]:
    normalized = value.strip().replace("—", "-").replace("–", "-")
    parts = [part.strip() for part in normalized.split("-", maxsplit=1)]
    if len(parts) != 2:
        raise ValueError("interval must contain '-'")
    start = parse_timecode(parts[0])
    end = parse_timecode(parts[1])
    if end <= start:
        raise ValueError("end must be greater than start")
    return start, end


def ffmpeg_time(value: float) -> str:
    return f"{value:.3f}".rstrip("0").rstrip(".")


def format_duration(seconds: float | int | None) -> str:
    if seconds is None:
        return "unknown"
    total = int(round(float(seconds)))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def format_bytes(size: int | None) -> str:
    if size is None:
        return "unknown"
    units = ["B", "KB", "MB", "GB"]
    value = float(size)
    for unit in units:
        if value < 1024 or unit == units[-1]:
            if unit == "B":
                return f"{int(value)} {unit}"
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{size} B"
