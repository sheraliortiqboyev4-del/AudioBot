import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from app.access import AccessStore
from app.bot import _session_card, _welcome_text
from app.i18n import set_current_language, tr
from app.keyboards import operations_keyboard
from app.storage import MediaSession


class LanguagePreferenceTests(unittest.TestCase):
    def test_language_preference_is_persisted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "authorized_users.json"
            first_store = AccessStore(path, "allowlist", set())
            first_store.set_language(123, "uz")

            reloaded_store = AccessStore(path, "allowlist", set())

            self.assertEqual(reloaded_store.get_language(123), "uz")
            self.assertFalse(reloaded_store.is_authorized(123))

    def test_language_translation_context_switches_and_defaults_to_russian(self) -> None:
        text = "Получить файл"

        set_current_language("uz")
        self.assertEqual(tr(text), "Faylni olish")
        self.assertEqual(
            tr("Добавляю тишину в начало и конец (3 с)"),
            "Boshiga va oxiriga sukut qo‘shilmoqda (3 soniya)",
        )

        set_current_language(None)
        self.assertEqual(tr(text), text)

    def test_welcome_and_file_card_are_fully_localized_in_uzbek(self) -> None:
        set_current_language("uz")
        welcome = _welcome_text(
            SimpleNamespace(
                max_input_size_mb=19,
                max_output_size_mb=49,
                max_concurrent_jobs=1,
            )
        )
        session = MediaSession(
            user_id=1,
            chat_id=1,
            kind="audio",
            work_dir=Path("."),
            path=Path("track.mp3"),
            file_name="track.mp3",
            mime_type=None,
            title=None,
            artist=None,
            album=None,
            created_at=0,
            updated_at=0,
        )
        card = _session_card(
            session,
            {"format": {"duration": "10"}, "streams": [{"codec_type": "audio", "codec_name": "mp3"}]},
        )
        button_texts = {
            button.text
            for row in operations_keyboard(session).inline_keyboard
            for button in row
        }

        self.assertIn("Tilni /language", welcome)
        self.assertIn("Joriy fayl", card)
        self.assertIn("Boshida va oxirida 2 soniya sukut", button_texts)
        self.assertIn("Boshida va oxirida 3 soniya sukut", button_texts)
        for text in (welcome, card):
            self.assertFalse(any("\u0400" <= character <= "\u04ff" for character in text))


if __name__ == "__main__":
    unittest.main()
