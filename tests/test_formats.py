"""Canvas, framing and export checks using only temporary local media."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

from instarocket.diagnostics.log import Journal
from instarocket.rendering.render import camera, render, titles, verify
from instarocket.rendering.video import FPS, run, validate_dimensions
from instarocket.storage import load


def shot(index):
    return {
        "id": index,
        "photo": {"file": "stripes.png"},
        "title": "Vogelen in Colombia",
        "line": "Waar landt de kolibrie?",
        "source": "upload",
        "focus_x": 50,
        "focus_y": 20 if index == 1 else 80,
        "motion": "still",
        "frames": 2 * FPS,
    }


class FormatTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_validate_rejects_bad_canvas_sizes(self):
        for width, height in [
            (361, 640),
            (1080, 1921),
            (1080.0, 1920),
            (0, 0),
            ("360", 640),
            (358, 640),
            (360, 722),
            (722, 360),
            (2162, 1082),
            (2160, 2160),
        ]:
            with self.subTest(width=width, height=height), self.assertRaises(ValueError):
                validate_dimensions(width, height)

    def test_title_bounds_and_camera_match_each_canvas(self):
        for width, height in [
            (1080, 1920),
            (1080, 1350),
            (1080, 1080),
            (1920, 1080),
            (360, 720),
            (720, 360),
            (682, 440),
        ]:
            self.assertEqual(validate_dimensions(width, height), (width, height))
            for index in (1, 2):
                with self.subTest(width=width, height=height, index=index):
                    scene = shot(index)
                    scene["motion"] = "in"
                    layer = self.root / "text.png"
                    titles(layer, scene, 8, 30, width, height)
                    with Image.open(layer) as image:
                        self.assertEqual(image.size, (width, height))
                        # The veil is navy. The red channel isolates the text and accent.
                        ink = image.getchannel("R").point(lambda x: 255 if x > 100 else 0)
                        left, top, right, bottom = ink.getbbox()
                        self.assertGreater(left, 0.05 * width)
                        self.assertLess(right, 0.95 * width)
                        self.assertGreater(top, 0.40 * height)
                        self.assertLess(bottom, 0.90 * height)
                    graph = camera(scene, 90, width, height)
                    self.assertIn(f"iw*{height}/{width}", graph)
                    self.assertIn(f"ih*{width}/{height}", graph)
                    self.assertIn(f"scale={3 * width}:{3 * height}", graph)
                    self.assertIn(f"d=90:s={width}x{height}:fps={FPS}", graph)

    def test_verify_rejects_wrong_aspect_ratio(self):
        video = {
            "codec_name": "h264",
            "width": 1080,
            "height": 1920,
            "pix_fmt": "yuv420p",
            "r_frame_rate": "30/1",
            "nb_frames": "900",
            "duration": "30",
        }
        audio = {"codec_name": "aac", "duration": "30"}
        with (
            patch(
                "instarocket.rendering.render.run",
                return_value=json.dumps({"streams": [video, audio]}),
            ),
            self.assertRaises(RuntimeError),
        ):
            verify(Path("sample.mp4"), 30, 1920, 1080)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg vereist")
    def test_landscape_export_from_portrait_keeps_focus_and_duration(self):
        assets = self.root / "assets"
        assets.mkdir()
        image = Image.new("RGB", (800, 1200), "red")
        ImageDraw.Draw(image).rectangle((0, 600, 800, 1200), fill="blue")
        image.save(assets / "stripes.png")
        log = Journal(self.root, "gpt-6.3-astra")
        settings = {"width": 640, "height": 360, "duration": 4, "music": None}
        render(log, settings, {"mood": "calm"}, [shot(1), shot(2)])
        video, audio = load(log.debug / "ffprobe.json")["streams"]
        self.assertEqual((video["width"], video["height"]), (640, 360))
        self.assertEqual(int(video["nb_frames"]), 4 * FPS)
        self.assertEqual(audio["channels"], 2)
        with Image.open(self.root / "cover.jpg") as cover:
            self.assertEqual(cover.size, (640, 360))
        self.assertEqual([x["frame"] for x in load(self.root / "montage.json")], [0, 60])
        # A plain resize would leave the upper part of both shots red. A correct
        # crop switches to blue when focusing the bottom half in the second shot.
        for second, dominant_channel in [(1, 0), (3, 2)]:
            sample = run(
                "ffmpeg",
                "-v",
                "error",
                "-ss",
                second,
                "-i",
                self.root / "reel.mp4",
                "-frames:v",
                1,
                "-vf",
                "crop=32:32:304:40,scale=1:1,format=rgb24",
                "-f",
                "rawvideo",
                "-",
            )
            self.assertEqual(len(sample), 3)
            self.assertGreater(sample[dominant_channel], 200)
