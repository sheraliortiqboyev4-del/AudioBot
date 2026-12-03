from __future__ import annotations

import asyncio
import logging
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from app.config import AppConfig
from app.media import sanitize_filename

logger = logging.getLogger(__name__)


@dataclass
class MediaSession:
    user_id: int
    chat_id: int
    kind: str
    work_dir: Path
    path: Path
    file_name: str
    mime_type: str | None
    title: str | None
    artist: str | None
    album: str | None
    created_at: float
    updated_at: float
    cover_path: Path | None = None
    background_source_path: Path | None = None
    background_music_path: Path | None = None
    background_volume_percent: int = 20

    @property
    def size(self) -> int:
        try:
            return self.path.stat().st_size
        except OSError:
            return 0


class SessionManager:
    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self._sessions: dict[int, MediaSession] = {}

    def create_download_path(self, user_id: int, file_name: str) -> tuple[Path, Path]:
        work_dir = self.config.tmp_dir / f"{user_id}_{int(time.time())}_{uuid4().hex[:8]}"
        work_dir.mkdir(parents=True, exist_ok=True)
        return work_dir, work_dir / sanitize_filename(file_name)

    def put(
        self,
        user_id: int,
        chat_id: int,
        kind: str,
        work_dir: Path,
        path: Path,
        file_name: str,
        mime_type: str | None,
        title: str | None = None,
        artist: str | None = None,
        album: str | None = None,
        cover_path: Path | None = None,
    ) -> MediaSession:
        now = time.time()
        old = self._sessions.get(user_id)
        if old and old.work_dir != work_dir:
            self._remove_dir_later(old.work_dir)

        session = MediaSession(
            user_id=user_id,
            chat_id=chat_id,
            kind=kind,
            work_dir=work_dir,
            path=path,
            file_name=sanitize_filename(file_name),
            mime_type=mime_type,
            title=title,
            artist=artist,
            album=album,
            created_at=now,
            updated_at=now,
            cover_path=cover_path,
        )
        self._sessions[user_id] = session
        return session

    def get(self, user_id: int | None) -> MediaSession | None:
        if user_id is None:
            return None
        return self._sessions.get(user_id)

    def replace_current(
        self,
        user_id: int,
        path: Path,
        file_name: str,
        kind: str | None = None,
        mime_type: str | None = None,
        title: str | None = None,
        artist: str | None = None,
        album: str | None = None,
        cover_path: Path | None = None,
        background_source_path: Path | None = None,
        background_music_path: Path | None = None,
        background_volume_percent: int | None = None,
    ) -> MediaSession | None:
        session = self._sessions.get(user_id)
        if not session:
            return None
        session.path = path
        session.file_name = sanitize_filename(file_name)
        if kind is not None:
            session.kind = kind
        if mime_type is not None:
            session.mime_type = mime_type
        if title is not None:
            session.title = title
        if artist is not None:
            session.artist = artist
        if album is not None:
            session.album = album
        if cover_path is not None:
            session.cover_path = cover_path
        session.background_source_path = background_source_path
        session.background_music_path = background_music_path
        session.background_volume_percent = background_volume_percent if background_volume_percent is not None else 20
        session.updated_at = time.time()
        return session

    def set_cover(self, user_id: int, cover_path: Path | None) -> MediaSession | None:
        session = self._sessions.get(user_id)
        if not session:
            return None
        session.cover_path = cover_path
        session.updated_at = time.time()
        return session

    def clear(self, user_id: int | None) -> bool:
        if user_id is None:
            return False
        session = self._sessions.pop(user_id, None)
        if not session:
            return False
        self._remove_dir_later(session.work_dir)
        return True

    def discard_work_dir(self, path: Path) -> None:
        self._remove_dir_later(path)

    def output_path(self, session: MediaSession, suffix: str, extension: str | None = None) -> Path:
        current_ext = session.path.suffix or ".bin"
        ext = extension or current_ext
        if not ext.startswith("."):
            ext = "." + ext
        stem = session.path.stem[:80]
        name = sanitize_filename(f"{stem}_{suffix}_{int(time.time())}{ext}", fallback=f"result{ext}")
        return session.work_dir / name

    def _remove_dir_later(self, path: Path) -> None:
        async def remove() -> None:
            await asyncio.sleep(0)
            try:
                await asyncio.to_thread(shutil.rmtree, path, ignore_errors=True)
            except OSError:
                logger.exception("Failed to remove temp dir %s", path)

        asyncio.create_task(remove())

    async def cleanup_loop(self) -> None:
        while True:
            await asyncio.sleep(1800)
            await self.cleanup_expired()

    async def cleanup_expired(self) -> None:
        cutoff = time.time() - self.config.temp_ttl_minutes * 60
        expired_users = [
            user_id
            for user_id, session in self._sessions.items()
            if session.updated_at < cutoff
        ]
        for user_id in expired_users:
            self.clear(user_id)

        if not self.config.tmp_dir.exists():
            return
        for child in self.config.tmp_dir.iterdir():
            try:
                if child.is_dir() and child.stat().st_mtime < cutoff:
                    await asyncio.to_thread(shutil.rmtree, child, ignore_errors=True)
            except OSError:
                logger.exception("Failed to clean temp path %s", child)
