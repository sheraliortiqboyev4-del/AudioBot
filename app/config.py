from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


def _parse_int(name: str, default: int, minimum: int | None = None) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        value = default
    else:
        try:
            value = int(raw)
        except ValueError as exc:
            raise ValueError(f"{name} must be an integer") from exc
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} must be >= {minimum}")
    return value


def _parse_user_ids(raw: str | None) -> set[int]:
    if not raw:
        return set()
    result: set[int] = set()
    for item in raw.replace(";", ",").split(","):
        item = item.strip()
        if not item:
            continue
        try:
            result.add(int(item))
        except ValueError as exc:
            raise ValueError(f"Invalid Telegram user id in ALLOWED_USER_IDS: {item}") from exc
    return result


@dataclass(frozen=True)
class AppConfig:
    bot_token: str
    access_mode: str
    invite_code: str | None
    allowed_user_ids: set[int]
    max_input_size_mb: int
    max_output_size_mb: int
    max_concurrent_jobs: int
    ffmpeg_timeout_seconds: int
    audio_bitrate: str
    data_dir: Path
    tmp_dir: Path
    temp_ttl_minutes: int
    log_level: str

    @property
    def max_input_bytes(self) -> int:
        return self.max_input_size_mb * 1024 * 1024

    @property
    def max_output_bytes(self) -> int:
        return self.max_output_size_mb * 1024 * 1024

    @property
    def access_store_path(self) -> Path:
        return self.data_dir / "authorized_users.json"

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.tmp_dir.mkdir(parents=True, exist_ok=True)

    @classmethod
    def from_env(cls) -> "AppConfig":
        load_dotenv()

        bot_token = os.getenv("BOT_TOKEN", "").strip()
        if not bot_token or bot_token == "123456789:replace_me":
            raise ValueError("Set BOT_TOKEN in .env")

        access_mode = os.getenv("ACCESS_MODE", "invite").strip().lower()
        if access_mode not in {"open", "invite", "allowlist"}:
            raise ValueError("ACCESS_MODE must be one of: open, invite, allowlist")

        invite_code = os.getenv("INVITE_CODE", "").strip() or None
        if access_mode == "invite" and not invite_code:
            raise ValueError("Set INVITE_CODE when ACCESS_MODE=invite")
        if access_mode == "invite" and invite_code == "change-this-to-a-long-random-string":
            raise ValueError("Change INVITE_CODE before running the bot")

        data_dir = Path(os.getenv("DATA_DIR", "./data")).expanduser()
        tmp_dir = Path(os.getenv("TMP_DIR", str(data_dir / "tmp"))).expanduser()

        return cls(
            bot_token=bot_token,
            access_mode=access_mode,
            invite_code=invite_code,
            allowed_user_ids=_parse_user_ids(os.getenv("ALLOWED_USER_IDS")),
            max_input_size_mb=_parse_int("MAX_INPUT_SIZE_MB", 19, minimum=1),
            max_output_size_mb=_parse_int("MAX_OUTPUT_SIZE_MB", 49, minimum=1),
            max_concurrent_jobs=_parse_int("MAX_CONCURRENT_JOBS", 1, minimum=1),
            ffmpeg_timeout_seconds=_parse_int("FFMPEG_TIMEOUT_SECONDS", 900, minimum=10),
            audio_bitrate=os.getenv("AUDIO_BITRATE", "192k").strip() or "192k",
            data_dir=data_dir,
            tmp_dir=tmp_dir,
            temp_ttl_minutes=_parse_int("TEMP_TTL_MINUTES", 360, minimum=5),
            log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper() or "INFO",
        )
