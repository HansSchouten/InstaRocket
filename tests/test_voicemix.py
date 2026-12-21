"""Synthetic tones check sync, tempo, ducking and headroom without downloading a voice."""

import shutil
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

from instarocket.diagnostics.log import Journal
from instarocket.rendering.render import render
from instarocket.rendering.sound import RATE
from instarocket.rendering.video import frame_cuts, run
from instarocket.voice.mix import mix_audio
from instarocket.voice.synthesis import VOICES


def tone(path, seconds, rate=22050, hz=440, stereo=False, padding=0.0):
    t = np.arange(round(seconds * rate)) / rate
    wavelet = np.pad(np.sin(2 * np.pi * hz * t), round(rate * padding))
    # Opposite phases allow independent measurement of the mono voice (mid)
    # and stereo background (side) in the final mix.
    samples = np.stack([wavelet, -wavelet], axis=1) if stereo else wavelet
    with wave.open(str(path), "wb") as stream:
        stream.setparams((2 if stereo else 1, 2, rate, 0, "NONE", ""))
        stream.writeframes(np.rint(samples * 30000).astype("<i2").tobytes())
    return path


class VoiceMixTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.scenes = [{"frames": 91}, {"frames": 60}, {"frames": 89}]
        self.music = tone(self.root / "music.wav", 1, rate=44100, hz=180, stereo=True)

    def test_equal_and_edited_cuts_match_video_frames(self):
        self.assertEqual(frame_cuts([{}] * 4, 13), [0, 98, 195, 292, 390])
        self.assertEqual(frame_cuts(self.scenes, 8), [0, 91, 151, 240])
        with self.assertRaises(ValueError):
            frame_cuts(self.scenes, 7)

    def test_overlong_line_reports_scene_and_suggestion(self):
        voice = tone(self.root / "long.wav", 2.48)
        with self.assertRaisesRegex(ValueError, "scène 02.*Kort de tekst"):
            mix_audio(8, self.scenes, [None, voice, None], self.music, self.root)

    def test_silent_wav_diagnostic(self):
        voice = tone(self.root / "empty.wav", 2, hz=0)
        with self.assertRaisesRegex(ValueError, "scène 03"):
            mix_audio(8, self.scenes, [None, None, voice], self.music, self.root)

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg vereist")
    def test_pitch_sync_and_ducking_with_stereo_background(self):
        voice = tone(self.root / "voice.wav", 2.25, padding=0.4)
        mixed = mix_audio(8, self.scenes, [None, voice, None], self.music, self.root)
        with wave.open(str(mixed), "rb") as wav:
            self.assertEqual(wav.getnframes(), 8 * RATE)
            self.assertEqual(wav.getframerate(), RATE)
            self.assertEqual(wav.getnchannels(), 2)
            raw = wav.readframes(wav.getnframes())
        stereo = np.frombuffer(raw, dtype="<i2").reshape(-1, 2).astype(float) / 32767
        self.assertLessEqual(np.abs(stereo).max(), 0.921)
        mid = stereo.mean(axis=1)
        side = (stereo[:, 0] - stereo[:, 1]) / 2
        active = np.flatnonzero(np.abs(mid) > 0.01)
        start, end = 91 * RATE // 30, 151 * RATE // 30
        self.assertTrue(start + 0.1 * RATE < active[0] < start + 0.2 * RATE)
        self.assertTrue(end - 0.35 * RATE < active[-1] < end - 0.09 * RATE)
        self.assertAlmostEqual(float(np.std(side[:RATE])), 0.10, places=2)
        self.assertAlmostEqual(float(np.std(side[-RATE:])), 0.10, places=2)
        speech = slice(start + RATE // 2, start + RATE + RATE // 2)
        self.assertLess(np.std(side[speech]), 0.03)
        self.assertGreater(np.std(mid[speech]), 0.13)
        # A one-second analysis window has 1 Hz per frequency bin.
        pitch = np.argmax(abs(np.fft.rfft(mid[speech])))
        self.assertLessEqual(abs(pitch - 440), 2)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg vereist")
    def test_video_render_keeps_last_line_in_sync_through_aac(self):
        assets = self.root / "assets"
        assets.mkdir()
        Image.new("RGB", (900, 500), "grey").save(assets / "sample.png")
        log = Journal(self.root, "gpt-6.3-astra")
        project = {
            "width": 360,
            "height": 360,
            "duration": 4,
            "music": str(self.music),
            "voice": next(iter(VOICES)),
        }
        scene = {
            "photo": {"file": "sample.png"},
            "title": "Japan",
            "line": "De zon komt op",
            "source": "upload",
            "focus_x": 50,
            "focus_y": 50,
        }
        scenes = [scene | {"id": 1}, scene | {"id": 2, "narration": "Een korte zin."}]
        voice = tone(self.root / "sample.wav", 2.22, padding=0.16)
        with patch("instarocket.voice.synthesis.speak", return_value=voice) as speech:
            render(log, project, {"mood": "calm"}, scenes)
            speech.assert_called_once_with(project["voice"], "Een korte zin.")
        raw = run(
            "ffmpeg",
            "-v",
            "error",
            "-i",
            self.root / "reel.mp4",
            "-vn",
            "-ac",
            "2",
            "-ar",
            RATE,
            "-f",
            "f32le",
            "-",
        )
        mid = np.frombuffer(raw, dtype="<f4").reshape(-1, 2).mean(axis=1)
        active = np.flatnonzero(np.abs(mid) > 0.06)
        self.assertTrue(2.10 < active[0] / RATE < 2.22)
        self.assertTrue(3.65 < active[-1] / RATE < 3.91)
