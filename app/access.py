from __future__ import annotations

import json
import logging
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path

from app.i18n import SUPPORTED_LANGUAGES

logger = logging.getLogger(__name__)


@dataclass
class AuthorizedUser:
    user_id: int
    username: str | None
    full_name: str
    added_at: str


class AccessStore:
    def __init__(self, path: Path, mode: str, allowed_user_ids: set[int]) -> None:
        self.path = path
        self.mode = mode
        self.allowed_user_ids = set(allowed_user_ids)
        self._users: dict[int, AuthorizedUser] = {}
        self._languages: dict[int, str] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            logger.exception("Failed to read access store %s", self.path)
            return

        for item in payload.get("users", []):
            try:
                user = AuthorizedUser(
                    user_id=int(item["user_id"]),
                    username=item.get("username"),
                    full_name=str(item.get("full_name") or ""),
                    added_at=str(item.get("added_at") or ""),
                )
            except (KeyError, TypeError, ValueError):
                continue
            self._users[user.user_id] = user
        languages = payload.get("languages", {})
        if isinstance(languages, dict):
            for user_id, language in languages.items():
                try:
                    parsed_user_id = int(user_id)
                except (TypeError, ValueError):
                    continue
                if language in SUPPORTED_LANGUAGES:
                    self._languages[parsed_user_id] = language

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "users": [asdict(user) for user in self._users.values()],
            "languages": {str(user_id): language for user_id, language in self._languages.items()},
        }
        temp_path = self.path.with_suffix(".tmp")
        temp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        temp_path.replace(self.path)

    def is_authorized(self, user_id: int | None) -> bool:
        if user_id is None:
            return False
        if self.mode == "open":
            return True
        if user_id in self.allowed_user_ids:
            return True
        return user_id in self._users

    def authorize(self, user_id: int, username: str | None, full_name: str) -> None:
        self._users[user_id] = AuthorizedUser(
            user_id=user_id,
            username=username,
            full_name=full_name,
            added_at=datetime.now(timezone.utc).isoformat(),
        )
        self._save()

    def get_language(self, user_id: int) -> str | None:
        return self._languages.get(user_id)

    def set_language(self, user_id: int, language: str) -> None:
        if language not in SUPPORTED_LANGUAGES:
            raise ValueError(f"Unsupported language: {language}")
        self._languages[user_id] = language
        self._save()

    def list_users(self) -> list[AuthorizedUser]:
        users = list(self._users.values())
        users.sort(key=lambda item: item.added_at)
        return users

