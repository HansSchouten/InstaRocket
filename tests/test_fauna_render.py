"""Local proofs for the three FaunaMap formats. These tests never request media."""

import shutil
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageChops

from instarocket.diagnostics.log import Journal
from instarocket.faunamap.artwork import Artwork, preview, silence
from instarocket.faunamap.formats import COUNTRY, PHOTO, QUIZ
from instarocket.rendering.render import render
from instarocket.rendering.sound import RATE
from instarocket.rendering.video import FPS, run
from instarocket.storage import load, save

FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


class FaunaRenderTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.assets = self.root / "assets"
        self.assets.mkdir()
        self.log = Journal(self.root, "gpt-6.3-astra")
        self.enterContext(patch("instarocket.voice.synthesis.speak", side_effect=AssertionError))

    def fixture(self, kind, count):
        project = {
            "blueprint": {"format": kind},
            "fauna": {
                "species": "Test species",
                "scientific": "Aves exemplum",
                "country": "Netherlands",
                "week": 21,
                "photographer": "Maker",
            },
            "width": 360,
            "height": 640,
            "voice": "",
            "music": None,
            "duration": 2 * count,
        }
        scenes = []
        for i in range(count):
            name = f"{i if kind == COUNTRY else 0}.png"
            Image.new("RGB", (640, 640), "red").save(self.assets / name)
            scenes.append(
                {
                    "id": i + 1,
                    "source": "upload",
                    "title": f"Shot {i + 1}",
                    "photo": {"file": name},
                    "line": "A closer look",
                    "frames": 2 * FPS,
                    "motion": "still",
                    "focus_x": 50,
                    "focus_y": 50,
                }
            )
        board = {"mood": "calm", "scenes": [{"place": "Texel"} for _ in scenes]}
        save(self.root / "project.json", project)
        save(self.root / "storyboard.json", board)
        return project, board, scenes

    def test_country_poster_follows_the_three_selected_birds(self):
        project, board, scenes = self.fixture(COUNTRY, 5)
        art = Artwork(self.root, project, board, scenes, 360, 640)
        before = art.layer(0)
        Image.new("RGB", (640, 640), "blue").save(self.assets / "2.png")
        after = art.layer(0)
        self.assertIsNotNone(
            ImageChops.difference(before.convert("RGB"), after.convert("RGB")).getbbox()
        )
        bottom = art.layer(1)
        scenes[1]["text_position"] = "top"
        top = art.layer(1)
        self.assertGreater(top.getpixel((20, 175))[3], bottom.getpixel((20, 175))[3])
        self.assertEqual(art.layer(4).size, (360, 640))

    def test_quiz_intro_and_clue_can_be_proved_without_any_bird_file(self):
        project, board, scenes = self.fixture(QUIZ, 4)
        (self.assets / "0.png").unlink()
        save(self.root / "montage.json", [s | {"file": "0.png"} for s in scenes])
        opening = preview(self.root, index=1, width=360, height=640)
        clue = preview(self.root, index=2, width=360, height=640)
        self.assertNotEqual(opening.tobytes(), clue.tobytes())
        with self.assertRaises(FileNotFoundError):
            preview(self.root, index=3, width=360, height=640)
        with self.assertRaisesRegex(ValueError, "4"):
            Artwork(self.root, project, board, scenes[:3], 360, 640)

    def audio(self):
        pcm = run(
            "ffmpeg",
            "-v",
            "error",
            "-nostdin",
            "-i",
            self.root / "reel.mp4",
            "-vn",
            "-ac",
            1,
            "-ar",
            RATE,
            "-f",
            "f32le",
            "-",
        )
        return np.frombuffer(pcm, dtype="<f4")

    @unittest.skipUnless(FFMPEG, "FFmpeg en FFprobe vereist")
    def test_photo_of_the_week_has_a_silent_aac_track_without_music_or_voice(self):
        opts, board, scenes = self.fixture(PHOTO, 3)
        with patch("instarocket.rendering.render.score", side_effect=AssertionError):
            render(self.log, opts, board, scenes)
        self.assertEqual(float(np.abs(self.audio()).max()), 0)
        self.assertEqual(preview(self.root, index=1).size, (540, 960))
        self.assertEqual(preview(self.root, index=3).size, (540, 960))

    @unittest.skipUnless(FFMPEG, "FFmpeg en FFprobe vereist")
    def test_quiz_hides_every_frame_before_reveal_and_reserves_the_sound_slot(self):
        opts, board, scenes = self.fixture(QUIZ, 4)
        opts["music"] = str(self.root / "silence.wav")
        silence(opts["music"], opts["duration"])
        # A stale sentence from a prior edit must not compete with the recording.
        scenes[1]["narration"] = "Unused"
        with wave.open(str(self.root / "bird-call.wav"), "wb") as call:
            rate = 24000
            call.setparams((1, 2, rate, rate, "NONE", ""))
            call.writeframes(
                (4500 * np.sin(np.arange(rate) * 2 * np.pi * 880 / rate)).astype("<i2").tobytes()
            )
        with patch("instarocket.voice.synthesis.mix_voiceover", side_effect=AssertionError):
            render(self.log, opts, board, scenes)
        # The only red pixels in this part of the frame come from the source image.
        # Check *every* decoded frame through both crossfades.
        pixels = run(
            "ffmpeg",
            "-v",
            "error",
            "-nostdin",
            "-i",
            self.root / "reel.mp4",
            "-an",
            "-vf",
            "crop=280:240:40:100,scale=12:12,format=rgb24",
            "-f",
            "rawvideo",
            "-",
        )
        video = np.frombuffer(pixels, dtype="uint8").reshape(-1, 12, 12, 3)
        self.assertEqual(len(video), 8 * FPS)
        visible = ((video[:, :, :, 0] > 200) & (video[:, :, :, 1] < 65)).any(axis=(1, 2))
        self.assertFalse(visible[: 4 * FPS].any())
        self.assertTrue(visible[5 * FPS])
        self.assertEqual([s["file"] for s in load(self.root / "montage.json")], ["0.png"] * 4)
        samples = self.audio()
        self.assertLess(float(np.max(np.abs(samples[: 2 * RATE]))), 0.001)
        self.assertGreater(float(np.max(np.abs(samples[2 * RATE : 4 * RATE]))), 0.08)
        self.assertLess(float(np.max(np.abs(samples[4 * RATE :]))), 0.001)


if __name__ == "__main__":
    unittest.main()
