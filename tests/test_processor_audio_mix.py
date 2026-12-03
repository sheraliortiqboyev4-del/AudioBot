import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from app.processor import MediaProcessingError, MediaProcessor


class MediaProcessorAudioMixTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.directory = Path(self.temp_dir.name)
        self.processor = MediaProcessor(
            SimpleNamespace(
                audio_bitrate="192k",
                max_concurrent_jobs=1,
                ffmpeg_timeout_seconds=900,
            )
        )
        self.command: list[str] | None = None

        async def fake_run(args: list[str], _timeout: int | None = None) -> tuple[str, str]:
            self.command = args
            Path(args[-1]).write_bytes(b"processed")
            return "", ""

        self.processor._run = fake_run

    async def test_merge_concatenates_inputs_in_given_order(self) -> None:
        first = self.directory / "first.ogg"
        second = self.directory / "second.wav"
        output = self.directory / "merged.mp3"

        await self.processor.merge_audio([first, second], output)

        self.assertIn(str(first), self.command)
        self.assertIn(str(second), self.command)
        self.assertLess(self.command.index(str(first)), self.command.index(str(second)))
        filter_complex = self.command[self.command.index("-filter_complex") + 1]
        self.assertIn("concat=n=2:v=0:a=1[outa]", filter_complex)
        self.assertTrue(output.exists())

    async def test_voice_tag_is_concatenated_before_main_audio(self) -> None:
        main = self.directory / "main.mp3"
        tag = self.directory / "tag.ogg"
        output = self.directory / "tagged.mp3"

        await self.processor.add_voice_tag(main, tag, output)

        self.assertLess(self.command.index(str(tag)), self.command.index(str(main)))
        metadata_index = self.command.index("-map_metadata")
        self.assertEqual(self.command[metadata_index + 1], "1")

    async def test_background_music_loops_and_uses_requested_volume(self) -> None:
        main = self.directory / "main.mp3"
        background = self.directory / "background.wav"
        output = self.directory / "mixed.mp3"

        await self.processor.mix_background(main, background, output, 35)

        loop_index = self.command.index("-stream_loop")
        self.assertEqual(self.command[loop_index + 1], "-1")
        filter_complex = self.command[self.command.index("-filter_complex") + 1]
        self.assertIn("volume=0.35[bg]", filter_complex)
        self.assertIn("amix=inputs=2:duration=first", filter_complex)
        self.assertTrue(output.exists())

    async def test_background_volume_out_of_range_is_rejected(self) -> None:
        with self.assertRaises(MediaProcessingError):
            await self.processor.mix_background(
                self.directory / "main.mp3",
                self.directory / "background.wav",
                self.directory / "mixed.mp3",
                101,
            )
        self.assertIsNone(self.command)

    async def test_silence_is_added_before_and_after_the_audio(self) -> None:
        source = self.directory / "main.wav"
        output = self.directory / "with_silence.mp3"

        await self.processor.add_silence(source, output, 3)

        filter_complex = self.command[self.command.index("-filter_complex") + 1]
        self.assertIn("anullsrc=r=44100:cl=stereo:d=3", filter_complex)
        self.assertIn("[start][audio][end]concat=n=3:v=0:a=1[outa]", filter_complex)
        self.assertIn("-map_metadata", self.command)
        self.assertTrue(output.exists())

    async def test_silence_duration_is_limited_to_two_or_three_seconds(self) -> None:
        with self.assertRaises(MediaProcessingError):
            await self.processor.add_silence(
                self.directory / "main.wav",
                self.directory / "with_silence.mp3",
                4,
            )
        self.assertIsNone(self.command)


if __name__ == "__main__":
    unittest.main()
