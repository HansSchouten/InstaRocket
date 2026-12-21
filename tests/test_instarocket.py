import json
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from instarocket.diagnostics.log import PRICING, Journal, costs
from instarocket.diagnostics.report import report
from instarocket.generation.codex import environment
from instarocket.generation.media import collect, export
from instarocket.generation.plan import types
from instarocket.generation.providers import allowed
from instarocket.rendering.render import composition, verify
from instarocket.rendering.sound import score
from instarocket.storage import load, save


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "assets").mkdir()
        self.project = {
            "mode": "hybrid",
            "prompt": "<html>",
            "duration": 12,
            "model": "gpt-6.3-astra",
        }
        save(self.root / "project.json", self.project)
        self.log = Journal(self.root, self.project["model"])

    def test_tokens_are_not_double_counted(self):
        usage = {
            "input_tokens": 1000,
            "cached_input_tokens": 250,
            "output_tokens": 125,
            "reasoning_output_tokens": 30,
        }
        value = costs(self.log.model, usage, 2, 1, load(PRICING))
        self.assertEqual(value["total_tokens"], 1125)
        self.assertAlmostEqual(value["tokens_usd"], (750 * 8 + 250 * 0.4 + 125 * 40) / 1e6)
        self.assertAlmostEqual(value["estimated_usd"], 0.1031)
        with self.assertRaises(ValueError):
            costs(
                self.log.model, {"input_tokens": 1, "cached_input_tokens": 2}, 0, 0, load(PRICING)
            )

    def test_resume_multiple_turns_and_unknown(self):
        with self.log.track("a", ai=True):
            self.log.event("prompt", text="<script>test</script>")
            self.log.usage({"input_tokens": 10, "output_tokens": 1})
            self.log.usage({"input_tokens": 20, "output_tokens": 2})
        log = Journal(self.root, self.log.model)
        with self.assertRaises(RuntimeError), log.track("b", ai=True):
            raise RuntimeError("offline")
        with log.track("c"):
            pass
        self.assertEqual(log.flush()["unknown_steps"], [2])
        self.assertEqual(log.flush()["total_tokens"], 33)
        log.event("finished", success=True)
        report(self.root)
        html = (self.root / "debug" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_no_api_key_in_cli(self):
        with patch.dict(
            "os.environ",
            {"OPENAI_API_KEY": "fake", "CODEX_API_KEY": "fake", "CODEX_ACCESS_TOKEN": "fake"},
        ):
            self.assertFalse(
                {"OPENAI_API_KEY", "CODEX_API_KEY", "CODEX_ACCESS_TOKEN"} & environment().keys()
            )

    def test_photos_and_modes(self):
        self.assertTrue(allowed("https://pd.w.org/test.jpg"))
        for url in [
            "file:///test",
            "https://upload.wikimedia.org.xyz/a",
            "https://example.com@pd.w.org/a",
            "https://127.0.0.1/test",
            "http://live.staticflickr.com/file",
        ]:
            self.assertFalse(allowed(url))
        self.assertEqual(types("hybrid", 8), ["ai"] + ["web"] * 6 + ["ai"])
        self.assertEqual(types("web", 5), ["web"] * 5)
        self.assertEqual(types("ai", 5), ["ai"] * 5)

    def test_workflow_with_cached_stills(self):
        board = {"scenes": []}
        answers = {"scenes": [], "caption": "Een dag in Japan", "hashtags": ["#Japan"]}
        for i, source in enumerate(types("hybrid", 4), 1):
            board["scenes"].append(
                {"id": i, "source": source, "subject": "Japan", "query": "Japan"}
            )
            answers["scenes"].append(
                {
                    "choice": 1,
                    "line": "De stad ontwaakt",
                    "title": "Japan",
                    "focus_x": 50,
                    "focus_y": 50,
                }
            )
            filename = f"{i:02}.png" if source == "ai" else f"{i:02}-1.jpg"
            Image.new("RGB", (20, 30), "blue").save(self.root / "assets" / filename)
            if source == "web":
                save(
                    self.root / "assets" / f"{i:02}-choices.json",
                    [
                        {
                            "file": filename,
                            "author": "A",
                            "url": "u",
                            "title": "Title",
                            "page": "p",
                            "license": "CC0",
                            "license_url": "l",
                        }
                    ],
                )
        with patch("instarocket.generation.media.find", side_effect=AssertionError("network")):
            choices, sheet = collect(self.log, board)
        self.assertTrue(sheet.is_file())
        scenes = export(self.root, board, choices, answers)
        post = (self.root / "post.txt").read_text(encoding="utf-8")
        for text in ["#Japan", "Een dag in Japan", "Title", "CC0", "1, 4"]:
            self.assertIn(text, post)
        with tempfile.TemporaryDirectory() as work:
            composition(self.root, Path(work), scenes, 12, "music.wav")
        self.assertEqual([c["frame"] for c in load(self.root / "montage.json")], [0, 90, 180, 270])

    def test_no_image_call_when_limit_zero(self):
        save(self.root / "project.json", {**self.project, "max_extra_ai": 0})
        with (
            patch("instarocket.generation.media.find", return_value=[]),
            patch("instarocket.generation.codex.image") as generate,
        ):
            with self.assertRaisesRegex(ValueError, "Geen geschikte foto"):
                collect(self.log, {"scenes": [{"id": 1, "source": "web", "query": "Kyoto"}]})
            generate.assert_not_called()

    def test_score(self):
        path = self.root / "score.wav"
        score(path, 3, 1, "calm")
        with wave.open(str(path)) as f:
            self.assertEqual(
                (f.getframerate(), f.getnchannels(), f.getnframes()), (48000, 2, 144000)
            )
            self.assertNotEqual(set(f.readframes(48000)), {0})

    def test_verify_rejects_bad_duration(self):
        streams = [
            {
                "codec_name": "h264",
                "pix_fmt": "yuv420p",
                "width": 1080,
                "height": 1920,
                "r_frame_rate": "30/1",
                "nb_frames": "900",
                "duration": "30",
            },
            {"codec_name": "aac", "duration": "29"},
        ]
        with (
            patch(
                "instarocket.rendering.render.run", return_value=json.dumps({"streams": streams})
            ),
            self.assertRaises(RuntimeError),
        ):
            verify(Path("x"), 30)
