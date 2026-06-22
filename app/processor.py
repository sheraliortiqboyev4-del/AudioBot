from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path

from app.config import AppConfig
from app.media import ffmpeg_time

logger = logging.getLogger(__name__)


class MediaProcessingError(Exception):
    pass


class MediaProcessor:
    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.semaphore = asyncio.Semaphore(config.max_concurrent_jobs)

    async def _run(self, args: list[str], timeout: int | None = None) -> tuple[str, str]:
        logger.info("Running command: %s", " ".join(args))
        process = await asyncio.create_subprocess_exec(
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(
                process.communicate(),
                timeout=timeout or self.config.ffmpeg_timeout_seconds,
            )
        except asyncio.TimeoutError as exc:
            process.kill()
            await process.wait()
            raise MediaProcessingError("Обработка заняла слишком много времени и была остановлена.") from exc

        stdout_text = stdout.decode("utf-8", errors="replace")
        stderr_text = stderr.decode("utf-8", errors="replace")
        if process.returncode != 0:
            tail = "\n".join(stderr_text.splitlines()[-8:])
            logger.warning("Media command failed: %s", tail)
            raise MediaProcessingError(tail or "ffmpeg вернул ошибку.")
        return stdout_text, stderr_text

    @staticmethod
    def _ensure_output(path: Path) -> None:
        if not path.exists() or path.stat().st_size == 0:
            raise MediaProcessingError("ffmpeg не создал выходной файл.")

    @staticmethod
    def supports_cover(path: Path) -> bool:
        return path.suffix.lower() in {".mp3", ".m4a", ".mp4"}

    async def extract_cover(self, source: Path, output: Path) -> Path | None:
        args = [
            "ffmpeg",
            "-hide_banner",
            "-y",
            "-i",
            str(source),
            "-an",
            "-map",
            "0:v:0",
            "-frames:v",
            "1",
            "-update",
            "1",
            "-q:v",
            "3",
            str(output),
        ]
        try:
            await self._run(args, timeout=60)
            self._ensure_output(output)
        except MediaProcessingError:
            return None
        return output

    async def prepare_cover(self, source: Path, output: Path) -> Path:
        args = [
            "ffmpeg",
            "-hide_banner",
            "-y",
            "-i",
            str(source),
            "-map",
            "0:v:0",
            "-frames:v",
            "1",
            "-vf",
            "scale=800:800:force_original_aspect_ratio=decrease",
            "-update",
            "1",
            "-q:v",
            "3",
            str(output),
        ]
        await self._run(args, timeout=60)
        self._ensure_output(output)
        return output

    async def embed_cover(self, source: Path, cover: Path, output: Path) -> Path:
        if not self.supports_cover(output):
            return source

        args = [
            "ffmpeg",
            "-hide_banner",
            "-y",
            "-i",
            str(source),
            "-i",
            str(cover),
            "-map",
            "0:a:0",
            "-map",
            "1:v:0",
            "-map_metadata",
            "0",
            "-c:a",
            "copy",
            "-c:v",
            "mjpeg",
            "-disposition:v:0",
            "attached_pic",
        ]
        if output.suffix.lower() == ".mp3":
            args.extend(["-id3v2_version", "3"])
        args.append(str(output))
        await self._run(args)
        self._ensure_output(output)
        return output

    async def write_metadata(
        self,
        source: Path,
        output: Path,
        title: str | None = None,
        artist: str | None = None,
        album: str | None = None,
    ) -> Path:
        args = ["ffmpeg", "-hide_banner", "-y", "-i", str(source), "-map", "0", "-c", "copy", "-id3v2_version", "3"]
        if title is not None:
            args.extend(["-metadata", f"title={title}"])
        if artist is not None:
            args.extend(["-metadata", f"artist={artist}"])
        if album is not None:
            args.extend(["-metadata", f"album={album}"])
        args.append(str(output))
        await self._run(args)
        self._ensure_output(output)
        return output

    async def trim(
        self,
        source: Path,
        output: Path,
        start: float,
        end: float,
        allow_audio_fallback: bool = True,
    ) -> Path:
        duration = max(end - start, 0.001)
        args = [
            "ffmpeg",
            "-hide_banner",
            "-y",
            "-ss",
            ffmpeg_time(start),
            "-i",
            str(source),
            "-t",
            ffmpeg_time(duration),
            "-map",
            "0",
            "-c",
            "copy",
            "-avoid_negative_ts",
            "make_zero",
            str(output),
        ]
        try:
            await self._run(args)
            self._ensure_output(output)
            return output
        except MediaProcessingError:
            if not allow_audio_fallback:
                raise
            fallback = output.with_suffix(".mp3")
            args = [
                "ffmpeg",
                "-hide_banner",
                "-y",
                "-ss",
                ffmpeg_time(start),
                "-i",
                str(source),
                "-t",
                ffmpeg_time(duration),
                "-map",
                "0:a:0",
                "-vn",
                "-c:a",
                "libmp3lame",
                "-b:a",
                self.config.audio_bitrate,
                str(fallback),
            ]
            await self._run(args)
            self._ensure_output(fallback)
            return fallback

    async def convert_audio(self, source: Path, output: Path, target_format: str) -> Path:
        target_format = target_format.lower()
        codec_args = {
            "mp3": ["-c:a", "libmp3lame", "-b:a", self.config.audio_bitrate],
            "m4a": ["-c:a", "aac", "-b:a", self.config.audio_bitrate],
            "wav": ["-c:a", "pcm_s16le"],
        }.get(target_format)
        if not codec_args:
            raise MediaProcessingError(f"Неподдерживаемый формат: {target_format}")

        args = [
            "ffmpeg",
            "-hide_banner",
            "-y",
            "-i",
            str(source),
            "-map",
            "0:a:0",
            "-vn",
            "-map_metadata",
            "0",
            *codec_args,
            str(output),
        ]
        await self._run(args)
        self._ensure_output(output)
        return output

    async def convert_to_mp3(self, source: Path, output: Path) -> Path:
        return await self.convert_audio(source, output, "mp3")

    async def extract_audio(self, source: Path, output: Path, target_format: str) -> Path:
        return await self.convert_audio(source, output, target_format)

    async def probe(self, source: Path) -> dict:
        stdout, _ = await self._run(
            [
                "ffprobe",
                "-v",
                "quiet",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                str(source),
            ],
            timeout=60,
        )
        try:
            return json.loads(stdout)
        except json.JSONDecodeError as exc:
            raise MediaProcessingError("ffprobe вернул некорректный JSON.") from exc
