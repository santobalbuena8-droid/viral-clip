"""Ventanas mock y parser VTT. No tocan red ni Gemini."""

from __future__ import annotations

import unittest

from app.pipeline.analyze import mock_clip_specs, transcript_from_vtt
from app.pipeline.errors import PipelineError


class MockWindowsTest(unittest.TestCase):
    def test_short_video_is_one_full_clip(self) -> None:
        specs = mock_clip_specs(60, 3)
        self.assertEqual(len(specs), 1)
        self.assertEqual((specs[0].start_sec, specs[0].end_sec), (0.0, 60.0))

    def test_long_video_scales_with_90s_clips(self) -> None:
        specs = mock_clip_specs(3600, 0)
        self.assertEqual(len(specs), 30)
        for spec in specs:
            self.assertTrue(75 <= spec.end_sec - spec.start_sec <= 100)
        for previous, nxt in zip(specs, specs[1:]):
            self.assertLessEqual(previous.end_sec, nxt.start_sec)

    def test_respects_a_single_requested_clip(self) -> None:
        specs = mock_clip_specs(60, 1)
        self.assertEqual(len(specs), 1)
        self.assertLess(specs[0].start_sec, 30)
        self.assertGreater(specs[0].end_sec, 30)

    def test_short_video_uses_one_window(self) -> None:
        specs = mock_clip_specs(18, 3)
        self.assertEqual(len(specs), 1)
        self.assertGreater(specs[0].end_sec, specs[0].start_sec)
        self.assertLess(specs[0].start_sec, 9)
        self.assertGreater(specs[0].end_sec, 9)

    def test_rejects_tiny_videos(self) -> None:
        with self.assertRaises(PipelineError):
            mock_clip_specs(2, 2)


class VttTest(unittest.TestCase):
    def test_drops_duplicate_auto_cues(self) -> None:
        raw = """WEBVTT

00:00:01.000 --> 00:00:03.000
Hola <c>gente</c>

00:00:03.000 --> 00:00:05.000
Hola gente

00:00:05.500 --> 00:00:08.000
Ahora sí empieza
"""
        text = transcript_from_vtt(raw)
        self.assertEqual(text.count("Hola gente"), 1)
        self.assertIn("[1.0] Hola gente", text)
        self.assertIn("[5.5] Ahora sí empieza", text)


if __name__ == "__main__":
    unittest.main()
