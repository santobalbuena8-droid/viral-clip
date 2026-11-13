"""La descarga no debe aceptar un WebM de solo audio ni un .part."""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app.config import max_duration_sec
from app.pipeline.download import select_playable_media
from app.pipeline.errors import PipelineError
from app.pipeline.render import render_clip


def _audio(path: Path) -> None:
    subprocess.run(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
            "-c:a", "libopus", str(path),
        ],
        check=True,
    )


def _video(path: Path, with_audio: bool) -> None:
    command = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", "color=c=0x204060:s=320x240:d=1:r=10",
    ]
    if with_audio:
        command.extend(["-f", "lavfi", "-i", "sine=frequency=440:duration=1", "-c:a", "aac"])
    else:
        command.append("-an")
    command.extend(["-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)])
    subprocess.run(command, check=True)


class SelectMediaTest(unittest.TestCase):
    def test_audio_only_webm_is_not_a_video(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            _audio(root / "source.f251-1.webm")
            (root / "source.f398.mp4.part").write_bytes(b"incomplete")
            self.assertIsNone(select_playable_media(root))

    def test_merges_video_with_loose_audio(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            _video(root / "source.f136.mp4", with_audio=False)
            _audio(root / "source.f251.webm")
            chosen = select_playable_media(root)
            self.assertIsNotNone(chosen)
            assert chosen is not None
            self.assertEqual(chosen.name, "source-merged.mp4")

    def test_render_refuses_audio_only(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            audio = root / "only.webm"
            _audio(audio)
            with self.assertRaises(PipelineError) as raised:
                render_clip(audio, root / "out.mp4", 0.0, 0.8)
            self.assertIn("no tiene pista de video", str(raised.exception))


class DurationLimitTest(unittest.TestCase):
    def test_zero_means_unlimited(self) -> None:
        with mock.patch.dict(os.environ, {"MAX_DURATION_SEC": "0"}):
            self.assertIsNone(max_duration_sec())

    def test_positive_limit_stays(self) -> None:
        with mock.patch.dict(os.environ, {"MAX_DURATION_SEC": "90"}):
            self.assertEqual(max_duration_sec(), 90)


if __name__ == "__main__":
    unittest.main()