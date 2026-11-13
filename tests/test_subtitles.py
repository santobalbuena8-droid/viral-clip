"""Estilo ASS y un frame real con el color quemado por libass."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from pydantic import ValidationError

from app.models import SubtitleStyle
from app.pipeline.analyze import estimate_virality
from app.pipeline.render import render_clip
from app.pipeline.subtitles import (
    ass_color,
    build_ass,
    captions_for_clip,
    font_name,
)


class AssStyleTest(unittest.TestCase):
    def test_ass_carries_the_chosen_style(self) -> None:
        style = SubtitleStyle(
            text_color="#FFE14A",
            outline_color="#102040",
            font_size=72,
            font_family="mono",
        )
        captions = captions_for_clip(
            vtt_text=None,
            start_sec=12,
            end_sec=20,
            fallback="El gancho",
        )
        ass = build_ass(captions, style, width=720, height=1280)
        self.assertIn("PlayResX: 720", ass)
        self.assertIn("PlayResY: 1280", ass)
        self.assertIn(font_name("mono"), ass)
        self.assertIn(ass_color("#FFE14A"), ass)
        self.assertIn(ass_color("#102040"), ass)
        self.assertIn(",72,", ass)
        self.assertIn("El gancho", ass)

    def test_vtt_cues_are_shifted_into_the_clip(self) -> None:
        vtt = """WEBVTT

00:00:10.000 --> 00:00:14.000
Primer tramo

00:00:30.000 --> 00:00:34.000
Fuera de este clip
"""
        captions = captions_for_clip(
            vtt_text=vtt,
            start_sec=9,
            end_sec=16,
            fallback="No debería usarse",
        )
        self.assertEqual(len(captions), 1)
        self.assertEqual(captions[0].text, "Primer tramo")
        self.assertAlmostEqual(captions[0].start_sec, 1.0, places=2)
        self.assertAlmostEqual(captions[0].end_sec, 5.0, places=2)

    def test_rejects_a_bad_color(self) -> None:
        with self.assertRaises(ValidationError):
            SubtitleStyle(text_color="amarillo")


class ViralityTest(unittest.TestCase):
    def test_hook_scores_higher_than_a_flat_clip(self) -> None:
        hook = estimate_virality(
            title="El gancho",
            reason="Arranca ya metido en el video, cuando el ritmo está arriba.",
            start_sec=10,
            end_sec=22,
            duration_sec=60,
            spoken_chars=80,
        )
        flat = estimate_virality(
            title="Corte",
            reason="Fragmento.",
            start_sec=0.2,
            end_sec=2.0,
            duration_sec=60,
            spoken_chars=0,
        )
        self.assertGreaterEqual(hook, 70)
        self.assertLessEqual(hook, 96)
        self.assertLess(flat, hook)
        self.assertGreaterEqual(flat, 8)

    def test_burned_file_does_not_include_the_badge(self) -> None:
        score = estimate_virality(
            title="El gancho",
            reason="Arranca ya metido en el video, cuando el ritmo está arriba.",
            start_sec=10,
            end_sec=22,
            duration_sec=60,
        )
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            source = root / "blue.mp4"
            dest = root / "clip.mp4"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i", "color=c=0x102050:s=1280x720:d=3:r=30",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(source),
                ],
                check=True,
            )
            render_clip(
                source,
                dest,
                0.2,
                2.6,
                captions=captions_for_clip(
                    vtt_text=None,
                    start_sec=0,
                    end_sec=3,
                    fallback="El gancho",
                ),
                style=SubtitleStyle(),
            )
            ass = dest.with_suffix(".ass").read_text(encoding="utf-8")
            self.assertNotIn("Viralidad", ass)
            self.assertNotIn(f"{score}%", ass)
            self.assertIn("El gancho", ass)
            frame = subprocess.check_output(
                [
                    "ffmpeg", "-v", "error", "-ss", "0.8", "-i", str(dest),
                    "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
                ]
            )
            from app.config import output_size
            width, height = output_size()
            stray = 0
            for y in range(0, int(height * 0.16)):
                row = y * width * 3
                for x in range(int(width * 0.62), width):
                    index = row + x * 3
                    red, green, blue = frame[index], frame[index + 1], frame[index + 2]
                    if abs(red - 16) + abs(green - 32) + abs(blue - 80) > 50:
                        stray += 1
            self.assertLess(stray, 30, "la esquina del MP4 no debería llevar el badge")


class BurnInTest(unittest.TestCase):
    def test_yellow_caption_is_in_the_pixels(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            source = root / "blue.mp4"
            dest = root / "clip.mp4"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i", "color=c=0x102050:s=1280x720:d=3:r=30",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(source),
                ],
                check=True,
            )
            render_clip(
                source,
                dest,
                0.2,
                2.6,
                captions=captions_for_clip(
                    vtt_text=None,
                    start_sec=0,
                    end_sec=3,
                    fallback="ESTILO",
                ),
                style=SubtitleStyle(text_color="#FFE14A", outline_color="#000000", font_size=72),
            )
            frame = subprocess.check_output(
                [
                    "ffmpeg", "-v", "error", "-ss", "0.8", "-i", str(dest),
                    "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
                ]
            )
            width, height = 1080, 1920
            self.assertEqual(len(frame), width * height * 3)
            yellow = 0
            # Franja baja, donde se apoya el subtítulo.
            for y in range(int(height * 0.62), int(height * 0.92)):
                row = y * width * 3
                for x in range(int(width * 0.2), int(width * 0.8)):
                    index = row + x * 3
                    red, green, blue = frame[index], frame[index + 1], frame[index + 2]
                    if red > 180 and green > 140 and red > blue + 40:
                        yellow += 1
            self.assertGreater(yellow, 80, "libass no dejó píxeles del color elegido")


if __name__ == "__main__":
    unittest.main()
