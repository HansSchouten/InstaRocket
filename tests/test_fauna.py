"""Series, editorial rules and cache coverage without a live model or network."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from instarocket.diagnostics.log import Journal
from instarocket.faunamap import series as fauna
from instarocket.generation import plan
from instarocket.storage import load, save
from instarocket.studio.workspace import Workspace


class FaunaTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.space = Workspace(self.root, [], [])
        fauna.install_series(self.space)
        self.ask = self.enterContext(patch("instarocket.generation.codex.ask"))

    def inputs(self, fmt, prompt=""):
        key = self.space.idea(
            {
                "project_id": "faunamap",
                "type_id": "preset-" + fmt,
                "folder": "fauna-" + fmt,
                "prompt": prompt,
            }
        )["post"]
        settings = self.space.plan_input(key, "faunamap")
        save(self.root / "project.json", settings)
        return settings, Journal(self.root, settings["model"])

    def test_seed_only_once_in_faunamap(self):
        view = self.space.overview("faunamap")
        self.assertEqual(len(view["groups"]), 3)
        self.assertEqual(len(view["types"]), 3)
        self.assertFalse(self.space.overview("falcotravel")["types"])
        self.assertFalse(self.space.overview("landrivals")["groups"])
        bp = view["types"][0]
        self.space.blueprint(
            {
                **bp,
                "project_id": "faunamap",
                "type_id": bp["id"],
                "instructions": "Bijzondere details. " * 900,
                "name": "Mijn stijl",
                "roles": [s["role"] for s in bp["scenes"]],
            }
        )
        reopened = Workspace(self.root, [], [])
        fauna.install_series(reopened)
        self.assertEqual(reopened.types[bp["id"]]["name"], "Mijn stijl")
        self.assertGreater(len(reopened.types[bp["id"]]["instructions"]), 16000)
        for t in view["types"]:
            self.assertEqual(t["id"], reopened.groups[t["folder"]]["default_type"])
            self.assertEqual(sum(r["frames"] for r in t["scenes"]), 30 * t["duration"])

    def generate_edit(self, settings, log, board, photo):
        options = [
            [
                {"fauna": photo, "title": "Photo A"},
                {"fauna": {"species": "Other"}, "title": "Other"},
            ]
        ] * len(board["scenes"])
        self.ask.return_value = {
            "caption": "The detail that made us stop.",
            "hashtags": ["#Nature", "Nature"],
            **{
                f"shot_{i + 1}": {
                    "choice": 1 if i == 0 else 2,
                    "focus_x": 50,
                    "focus_y": 50,
                    "narration": "A voice.",
                    "title": "Common Kingfisher",
                    "line": "Watch the wings",
                }
                for i in range(len(options))
            },
        }
        return plan.edit(log, settings["prompt"], board, options, "fake.jpg")

    def test_community_image_and_winner_stay_together(self):
        spec, log = self.inputs(fauna.PHOTO)
        board = plan.storyboard(log, spec["prompt"], 12, "web")
        self.ask.assert_not_called()
        edit = self.generate_edit(
            spec,
            log,
            board,
            {
                "species": "Tern",
                "photographer": "Ada",
                "week": 23,
                "observed": "2026-06-02",
                "latitude": 52,
            },
        )
        self.assertTrue(all(s["choice"] == 1 and not s["narration"] for s in edit["scenes"]))
        self.assertIn("Photo by Ada", edit["caption"])
        self.assertEqual(len(edit["hashtags"]), 5)
        self.assertNotIn("latitude", load(self.root / "project.json")["fauna"])
        self.assertNotIn("latitude", self.ask.call_args.args[1])
        self.assertEqual(plan.edit(log, "", board, [], None), edit)
        self.assertEqual(self.ask.call_count, 1)

    def test_quiz_conceals_answer_and_detects_missing_audio(self):
        spec, log = self.inputs(fauna.QUIZ, "IJsvogel. " + "Detail. " * 3000)
        self.ask.return_value = {
            "bird": {
                "species_en": "Common Kingfisher",
                "scientific": "Alcedo atthis",
                "query": "Kingfisher",
                "alternate": "Alcedo atthis",
                "place": "",
            }
        }
        board = plan.storyboard(log, spec["prompt"], 24, "web")
        self.assertGreater(len(self.ask.call_args.args[1]), 23000)
        edit = self.generate_edit(spec, log, board, {"species": "Common Kingfisher"})
        self.assertIn("No recording", self.ask.call_args.args[1])
        self.assertEqual(edit["scenes"][1]["narration"], "")
        self.assertNotIn("Kingfisher", str(edit["scenes"][:2]))
        self.assertEqual(edit["scenes"][2]["title"], "Common Kingfisher")
        self.assertTrue(all(s["choice"] == 1 for s in edit["scenes"]))

    def test_country_has_three_stops_and_short_location_labels(self):
        spec, log = self.inputs(fauna.COUNTRY, "Spanje")
        self.ask.return_value = {
            "country": "Spain",
            "country_code": "ES",
            "opening": "Doñana, where birds fly.",
            **{
                f"stop{i}": {
                    "species_en": f"Bird {i}",
                    "place": "Doñana. Look in open water.",
                    "scientific": "Latin name",
                    "query": "photo",
                    "alternate": "Latin name",
                }
                for i in (1, 2, 3)
            },
        }
        board = plan.storyboard(log, "Spanje", 30, "web")
        self.assertEqual(board["scenes"][0]["place"], "Doñana")
        self.assertEqual(board["scenes"][1]["place"], "Doñana")
        edit = self.generate_edit(spec, log, board, {"habitat": True})
        self.assertEqual(
            [s["title"] for s in edit["scenes"][:4]], ["Spain", "Bird 1", "Bird 2", "Bird 3"]
        )
        self.assertIn('"habitat":true', self.ask.call_args.args[1])
        self.assertEqual(edit["scenes"][0]["choice"], edit["scenes"][-1]["choice"])

    def test_focus_protects_bill_in_portrait_cut(self):
        focus = fauna.focus_for(
            {"focus_x": 30, "focus_y": 44, "x_min": 38, "x_max": 60},
            {"width": 1800, "height": 1200},
            {"width": 1080, "height": 1920},
        )
        self.assertGreaterEqual(focus["focus_x"], 45)
        self.assertEqual(focus["focus_y"], 44)
