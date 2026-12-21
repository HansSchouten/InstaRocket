"""Use disposable colours and scripted responses instead of source posts, APIs or assets."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

from instarocket.diagnostics.log import Journal
from instarocket.generation.codex import frame_description, image
from instarocket.generation.media import collect, export
from instarocket.generation.plan import edit, storyboard
from instarocket.rendering.render import composition
from instarocket.storage import load, save
from instarocket.studio.blueprint import make_blueprint


class BlueprintTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.log = Journal(self.root, "gpt-6.3-astra")
        self.photos = {
            "new.png": {"uid": 3, "kind": "ai", "added": True},
            "fallback.png": {"uid": 1, "kind": "ai"},
            "upload.png": {"uid": 2, "kind": "upload", "added": True},
        }
        for path, colour in zip(self.photos, ["red", "green", "blue"], strict=True):
            Image.new("RGB", (36, 36), colour).save(self.root / path)
        self.studio = SimpleNamespace(
            project={
                "mode": "hybrid",
                "prompt": "Vogelen in Japan",
                "duration": 12,
                "max_extra_ai": 0,
                "music": "original-track.wav",
                "width": 1080,
                "height": 1350,
            },
            duration=12,
            board={"mood": "calm", "scenes": [{"source": "web"}] * 4},
            library=lambda: self.photos,
            source=lambda name, photo: self.root / name,
        )
        self.draft = {
            "caption": "Ontdek Hokkaido. Zie jij de kraanvogel ook?",
            "hashtags": "#Japan #Hokkaido",
            "voice": "nl_NL-pim-medium",
            "scenes": [
                {
                    "uid": photo["uid"],
                    "file": path,
                    "motion": motion,
                    "frames": frames,
                    "title": "JAPAN",
                    "line": line,
                    "focus_x": 45,
                    "focus_y": 62,
                }
                for (path, photo), motion, frames, line in zip(
                    self.photos.items(),
                    ["in", "still", "out"],
                    [90, 120, 150],
                    ["Ontdek Hokkaido", "", "Ook de kraanvogel gezien?"],
                    strict=True,
                )
            ],
        }
        self.roles = ["", "Toon een lokale vogel van dichtbij", ""]
        self.brief = "Vogelen in Colombia"

    def snapshot(self):
        return make_blueprint(
            self.studio, self.draft, "Vogelen in Japan", "Zacht ochtendlicht", self.roles
        )

    def test_snapshot_is_local_and_tracks_selected_images(self):
        with patch("instarocket.generation.codex.ask", side_effect=AssertionError):
            template = self.snapshot()
        self.draft["scenes"][0]["frames"] = 60
        self.roles[1] = "changed"
        shots = template["scenes"]
        self.assertEqual([s["frames"] for s in shots], [90, 120, 150])
        self.assertEqual([s["motion"] for s in shots], ["in", "still", "out"])
        self.assertEqual([s["source"] for s in shots], ["ai", "web", "web"])
        self.assertEqual(
            [s["role"] for s in shots],
            ["Opening", "Toon een lokale vogel van dichtbij", "Afsluiting"],
        )
        self.assertEqual(shots[0]["palette"], ["#ff0000"])
        self.assertTrue(shots[-1]["line_question"])
        self.assertEqual(template["caption_sentences"], 2)
        self.assertEqual(template["mode"], "hybrid")
        self.assertEqual(template["max_extra_ai"], 0)
        self.assertEqual(template["voice"], "nl_NL-pim-medium")
        self.assertEqual(template["music"], "original-track.wav")
        for item in ["#Japan", "Hokkaido", "kraanvogel", "new.png"]:
            self.assertNotIn(item, json.dumps(template))

    def test_vogelen_in_japan_to_vogelen_in_colombia(self):
        template = self.snapshot()
        template["source_post"] = "post-japan"
        project = self.studio.project | {
            "prompt": self.brief,
            "blueprint": template,
            "voice": template["voice"],
        }
        save(self.root / "project.json", project)
        subjects = ["Andes", "Kolibrie", "Nevelwoud"]
        board_answer = {
            "title": "Colombia",
            "mood": "pulse",
            "scenes": [{"subject": s, "query": s, "image_prompt": s} for s in subjects],
        }
        edit_answer = {
            "scenes": [
                {
                    "title": s,
                    "line": "Kijk eens boven je",
                    "choice": 1,
                    "focus_x": 70,
                    "focus_y": 18,
                    "narration": "In  de Andes.",
                }
                for s in subjects
            ],
            "caption": "Zie jij de kolibrie?",
            "hashtags": ["#Colombia", "#Andes"],
        }
        photos = [
            [
                {
                    "title": s,
                    "file": f"{s}.jpg",
                    "author": "Local",
                    "page": "p",
                    "license": "CC0",
                    "license_url": "u",
                }
            ]
            for s in subjects
        ]
        with patch(
            "instarocket.generation.plan.ask", side_effect=[board_answer, edit_answer]
        ) as ask:
            board = storyboard(self.log, self.brief, 12, "hybrid")
            selection = edit(self.log, self.brief, board, photos, self.root / "sheet.jpg")
            self.assertEqual(board, storyboard(self.log, self.brief, 12, "hybrid"))
            self.assertEqual(selection, edit(self.log, self.brief, board, photos, None))
        self.assertEqual(ask.call_count, 2)
        for request in ask.call_args_list:
            prompt = request.args[1]
            for expected in [self.brief, "Zacht ochtendlicht", self.roles[1], "4:5", "#ff0000"]:
                self.assertIn(expected, prompt)
            for old in ["Japan", "post-japan", "Hokkaido", "original-track.wav", "9:16"]:
                self.assertNotIn(old, prompt)
        self.assertIn("[6, 8, 10]", ask.call_args.args[1])
        schema = ask.call_args.args[2]["properties"]["scenes"]["items"]
        self.assertIn("narration", schema["required"])
        self.assertEqual(board["mood"], "calm")
        final = export(self.root, board, photos, selection)
        self.assertEqual(final[0]["narration"], "In de Andes.")
        self.assertEqual(final[0]["title"], "ANDES")
        self.assertEqual(final[1]["line"], "")
        self.assertEqual(final[1]["focus_x"], 70)
        self.assertEqual([s["motion"] for s in final], ["in", "still", "out"])
        self.assertEqual([s["frames"] for s in final], [90, 120, 150])
        self.assertEqual([s["source"] for s in final], ["ai", "web", "web"])
        with patch("instarocket.rendering.render.titles"):
            composition(self.root, self.root, final, 12, "track.wav")
        self.assertEqual([s["frame"] for s in load(self.root / "montage.json")], [0, 90, 210])
        self.assertIn("#Colombia #Andes", (self.root / "post.txt").read_text(encoding="utf-8"))

    def test_no_voice_keeps_old_schema(self):
        self.studio.project["voice"] = "nl_NL-pim-medium"
        self.draft["voice"] = ""
        self.assertEqual(self.snapshot()["voice"], "")
        board = {"scenes": [{"id": 1, "subject": "Andes"}]}
        answer = {"scenes": [{"choice": 1}], "caption": "Andes", "hashtags": ["#Andes"]}
        with patch("instarocket.generation.plan.ask", return_value=answer) as ask:
            edit(self.log, self.brief, board, [[{"title": "Andes"}]], None)
            self.assertNotIn("narration", json.dumps(ask.call_args.args[2]))
            self.assertNotIn("voice-over", ask.call_args.args[1])

    def test_optional_fallback_inherits_colour_without_copying_original_content(self):
        project = self.studio.project | {"blueprint": self.snapshot()}
        save(self.root / "project.json", project)
        (self.root / "assets").mkdir()
        board = {
            "scenes": [{"source": "web", "subject": "Kolibrie", "query": "hummingbird", "id": 2}]
        }

        def fake_image(log, description, target):
            Image.new("RGB", (36, 36), "green").save(target)

        with (
            patch("instarocket.generation.media.find", return_value=[]),
            patch("instarocket.generation.codex.image", side_effect=fake_image) as generate,
        ):
            with self.assertRaisesRegex(ValueError, "Geen geschikte foto"):
                collect(self.log, board)
            generate.assert_not_called()
            save(self.root / "project.json", project | {"max_extra_ai": 1})
            collect(self.log, board)
            generate.assert_called_once()
            prompt = generate.call_args.args[1]
            for term in ["Kolibrie", "Zacht ochtendlicht", "#008000"]:
                self.assertIn(term, prompt)
            self.assertNotIn("Japan", prompt)

    def test_voice_without_blueprint_uses_default_scene_durations(self):
        save(self.root / "project.json", {"duration": 12, "voice": "nl_NL-pim-medium"})
        board = {"scenes": [{"id": i, "subject": "Andes"} for i in range(1, 5)]}
        answer = {
            "scenes": [{"choice": 1, "narration": "De Andes."} for _ in range(4)],
            "caption": "Andes",
            "hashtags": ["#Andes"],
        }
        with patch("instarocket.generation.plan.ask", return_value=answer) as ask:
            edit(self.log, self.brief, board, [[{"title": "Andes"}]] * 4, None)
            self.assertIn("[6, 6, 6, 6]", ask.call_args.args[1])

    def test_image_prompt_uses_project_dimensions(self):
        self.assertIn("9:16", frame_description({}))
        self.assertIn("1:1", frame_description({"width": 1080, "height": 1080}))
        save(self.root / "project.json", {"width": 1920, "height": 1080})
        source = self.root / "generated_images" / "new.png"
        source.parent.mkdir()
        source.write_bytes((self.root / "new.png").read_bytes())
        with (
            patch.dict(os.environ, {"CODEX_HOME": str(self.root)}),
            patch("instarocket.generation.codex.ask", return_value=str(source)) as ask,
            self.log.track("Mock", ai=True),
        ):
            image(self.log, "A hummingbird", self.root / "copy.png")
        self.assertIn("landscape 16:9 (1920x1080 px)", ask.call_args.args[1])
        self.assertNotIn("9:16", ask.call_args.args[1])

    def test_invalid_template_stops_before_generation(self):
        template = self.snapshot()
        template["scenes"][0]["frames"] = 60
        save(self.root / "project.json", {"blueprint": template})
        with (
            patch("instarocket.generation.plan.ask", side_effect=AssertionError),
            self.assertRaises(ValueError),
        ):
            storyboard(self.log, self.brief, 12, "hybrid")
        for name, instructions, roles in [
            ("", "", []),
            ("X" * 81, "", []),
            ("ok", "Y" * 32001, []),
            ("ok", "", ["x"]),
            ("ok", "", ["", "", "x" * 161]),
        ]:
            with self.assertRaises(ValueError):
                make_blueprint(self.studio, self.draft, name, instructions, roles)
