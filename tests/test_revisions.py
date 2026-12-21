"""Exercise model, search and FFmpeg boundaries with disposable, offline productions."""

import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from instarocket.storage import digest, load, save
from instarocket.studio.editor import Studio
from instarocket.studio.revisions import revise


def update(scene, field, value):
    return {"scene": scene, "field": field, "value": value}


def photo(file, author, scientific="Alcedo atthis"):
    return {
        "file": file,
        "author": author,
        "title": "Kingfisher",
        "page": "https://example.invalid/" + file,
        "license": "CC BY",
        "license_url": "https://example.invalid/license",
        "fauna": {
            "species": "Common Kingfisher",
            "scientific": scientific,
            "photographer": author,
            "species_nl": "IJsvogel",
        },
        "audio_credit": "Bird call by Test",
    }


def silent(message):
    pass


class RevisionTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("instarocket.studio.editor.OUTPUT", root))
        self.enterContext(
            patch("instarocket.generation.codex.check_login", side_effect=AssertionError)
        )
        self.enterContext(patch("instarocket.generation.media.find", side_effect=AssertionError))
        self.enterContext(patch("instarocket.voice.synthesis.install", side_effect=AssertionError))
        self.ask = self.enterContext(
            patch("instarocket.generation.codex.ask", side_effect=self.answer)
        )
        self.render = self.enterContext(
            patch("instarocket.studio.editor.render", side_effect=self.export)
        )
        self.root = root / "sample"
        self.assets = self.root / "assets"
        self.assets.mkdir(parents=True)
        self.edits = [update(1, "line", "A different perspective")]
        self.studio = self.production()

    def production(self, kind=""):
        count = {"photo-of-the-week": 3, "country-spotlight": 5}.get(kind, 4)
        source = photo("a.jpg", "First")
        project = {
            "model": "gpt-6.3-astra",
            "duration": count * 4,
            "voice": "",
            "blueprint": {"format": kind},
            "fauna": source["fauna"] if kind else {},
        }
        save(self.root / "project.json", project)
        save(
            self.root / "storyboard.json", {"scenes": [{"source": "web"}] * count, "mood": "pulse"}
        )
        save(
            self.root / "edit.json",
            {
                "scenes": [{"focus_x": 50, "focus_y": 50}] * count,
                "caption": "FaunaMap",
                "hashtags": ["#Nature"],
            },
        )
        save(
            self.root / "montage.json",
            [
                {
                    "file": "a.jpg",
                    "title": "Common Kingfisher" if i == 2 else "Bird",
                    "line": "Guess",
                    "frame": i * 120,
                    "source": "web",
                }
                for i in range(count)
            ],
        )
        save(self.root / "sources.json", [source] * count)
        pics = [source, photo("b.jpg", "Second"), photo("c.jpg", "Third", "Picus viridis")]
        save(self.assets / "01-choices.json", pics)
        for item in pics:
            (self.assets / item["file"]).write_bytes(b"fixture")
        (self.root / "reel.mp4").write_bytes(b"source")
        return Studio("sample")

    def answer(self, log, prompt, schema):
        log.usage({"input_tokens": 43, "output_tokens": 7})
        log.event("prompt", text=prompt)
        log.event("response", text="simulated response")
        return {"edits": self.edits, "reason": ""}

    @staticmethod
    def export(log, project, board, scenes):
        (log.root / "reel.mp4").write_bytes(b"copy")
        (log.root / "cover.jpg").write_bytes(b"cover")

    def test_revision_freezes_original_or_version_and_keeps_final(self):
        studio = self.studio
        draft = studio.defaults()
        draft["caption"] = "Active draft"
        studio.store(draft, digest(studio.defaults()))
        self.assertEqual(studio.final_version(), "")
        self.assertEqual(studio.set_final("original"), {"final": "original"})
        first = revise(studio, "original", "Change the hook", silent)
        self.assertEqual(first["tokens"], 50)
        key = first["version"]
        self.assertEqual(studio.draft_for(key)["caption"], "FaunaMap")
        self.assertEqual(studio.final_version(), "original")
        studio.set_final(key)
        self.edits = [update(0, "caption", "An invitation"), update(0, "hashtags", "#New #Bird")]
        next_key = revise(studio, key, "Change the post", silent)["version"]
        self.assertNotEqual(next_key, key)
        second = studio.draft_for(next_key)
        self.assertEqual(second["scenes"][0]["line"], "A different perspective")
        self.assertEqual(second["hashtags"], "#New #Bird")
        info = load(studio.version(next_key) / "ready.json")
        self.assertEqual((info["base_version"], info["prompt"]), (key, "Change the post"))
        repeated = revise(Studio("sample"), key, " Change the post ", silent)
        self.assertTrue(repeated["cached"])
        self.assertEqual((repeated["tokens"], repeated["version"]), (0, next_key))
        self.assertEqual(self.ask.call_count, 2)
        self.assertEqual(self.render.call_count, 2)
        self.assertEqual(Studio("sample").final_version(), key)
        self.assertEqual(studio.draft_for("draft"), draft)
        self.assertEqual((self.root / "reel.mp4").read_bytes(), b"source")
        self.assertEqual(studio.draft_for("original")["scenes"][0]["line"], "Guess")
        self.assertEqual(set(studio.versions()), {key, next_key})
        with self.assertRaises(ValueError):
            studio.set_final("draft")
        self.assertEqual(studio.final_version(), key)
        studio.set_final("")
        self.assertEqual(studio.final_version(), "")
        self.assertEqual(set(studio.versions()), {key, next_key})

    def test_queued_snapshot_motion_narration_and_exact_timeline(self):
        studio = self.studio
        snapshot = studio.draft()
        snapshot["caption"] = "Earlier draft"
        before = deepcopy(snapshot)
        self.edits = [
            update(0, "voice", "en_GB-cori-high"),
            update(1, "narration", "Look closely."),
            update(2, "motion", "in"),
            update(2, "focus_x", "22"),
            update(2, "focus_y", "66"),
            update(1, "frames", "180"),
            update(3, "title", "New title"),
        ]
        result = revise(studio, "draft", "x" * 32000, silent, snapshot=snapshot)
        new = studio.draft_for(result["version"])
        self.assertEqual(snapshot, before)
        self.assertEqual(new["caption"], "Earlier draft")
        self.assertEqual(new["voice"], "en_GB-cori-high")
        self.assertEqual(new["scenes"][0]["narration"], "Look closely.")
        self.assertEqual([r["frames"] for r in new["scenes"]], [180, 100, 100, 100])
        self.assertEqual(
            [new["scenes"][1][k] for k in ("motion", "focus_x", "focus_y")], ["in", 22, 66]
        )
        self.assertEqual(studio.draft(), studio.defaults())
        self.assertFalse(studio.path.exists())

    def test_invalid_requests_do_not_call_codex(self):
        for version, prompt in (("draft", " "), ("draft", "x" * 32001), ("../unknown", "test")):
            with self.assertRaises(ValueError):
                revise(self.studio, version, prompt, silent)
        with self.assertRaises(ValueError):
            revise(self.studio, "original", "Test", silent, snapshot=self.studio.draft())
        self.ask.assert_not_called()
        self.render.assert_not_called()

    def test_reject_unsafe_edits_and_malformed_patches_before_rendering_or_search(self):
        for changes in (
            [update(1, "file", "../changed.png")],
            [update(1, "photo", "../outside.jpg")],
            [update(0, "uid", "99")],
            [update(1, "motion", "spin")],
            [update(1, "focus_x", "101")],
            [update(1, "frames", "59")],
            [update(1, "frames", "333")],
            [update(5, "line", "bad")],
            [update(1, "title", "wrong"), update(1, "title", "again")],
            [update(0, "voice", "unknown")],
            [update(1, "search", "https://example.invalid")],
            [update(1, "search", "river"), update(1, "focus_y", "255")],
        ):
            self.edits = changes
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                revise(self.studio, "draft", "Test", silent)
        self.render.assert_not_called()
        self.assertEqual(self.studio.versions(), [])

    def test_retry_after_encoder_failure_reuses_validated_edits(self):
        self.render.side_effect = RuntimeError("encoder")
        with self.assertRaisesRegex(RuntimeError, "encoder"):
            revise(self.studio, "draft", "Try", silent)
        self.assertEqual(self.studio.versions(), [])
        self.render.side_effect = self.export
        result = revise(self.studio, "draft", "Try", silent)
        self.assertEqual(result["tokens"], 0)
        self.ask.assert_called_once()
        tasks = list((self.studio.base / "tasks").iterdir())
        self.assertEqual(len(tasks), 1)
        self.assertEqual(load(tasks[0] / "debug" / "usage.json")["total"]["total_tokens"], 50)

    def test_photo_search_is_limited_to_requested_scene_and_credits_follow(self):
        self.edits = [update(2, "search", "blue bird")]

        def find(log, shot, used):
            (log.root / "assets" / "found.jpg").write_bytes(b"new photo")
            return [photo("found.jpg", "Found")]

        with patch("instarocket.generation.media.find", side_effect=find) as lookup:
            result = revise(self.studio, "draft", "Find a new photo for shot 2", silent)
            lookup.assert_called_once()
        with patch.object(self.studio, "material", side_effect=AssertionError):
            reused = revise(self.studio, "draft", "Find a new photo for shot 2", silent)
            self.assertEqual(reused, {"version": result["version"], "cached": True, "tokens": 0})
        rows = self.studio.draft_for(result["version"])["scenes"]
        self.assertEqual([s["file"] == "a.jpg" for s in rows], [True, False, True, True])
        self.assertIn(
            "Found",
            (self.studio.version(result["version"]) / "post.txt").read_text(encoding="utf-8"),
        )

    def test_quiz_preserves_identity_credits_and_audio_across_the_whole_cut(self):
        studio = self.production("guess-bird-reel")
        (self.root / "bird-call.wav").write_bytes(b"audio")
        (self.root / "app-screen.jpg").write_bytes(b"screen")
        self.edits = [update(3, "photo", "b.jpg"), update(3, "text_position", "bottom")]
        version = revise(studio, "original", "Replace the photo and move the title", silent)[
            "version"
        ]
        folder = studio.version(version)
        self.assertEqual({s["file"] for s in studio.draft_for(version)["scenes"]}, {"b.jpg"})
        self.assertEqual(load(folder / "selection.json")[2]["text_position"], "bottom")
        self.assertEqual((folder / "bird-call.wav").read_bytes(), b"audio")
        self.assertEqual((folder / "app-screen.jpg").read_bytes(), b"screen")
        credits = (folder / "credits.txt").read_text(encoding="utf-8")
        self.assertEqual(credits.count("Bird call by Test"), 1)
        self.assertIn("Second", credits)
        self.assertNotIn("First", credits)
        self.assertEqual(load(folder / "project.json")["fauna"]["photographer"], "Second")
        self.assertEqual(studio.project["fauna"]["photographer"], "First")

    def test_quiz_rejects_spoilers_wrong_birds_and_spoken_countdown(self):
        studio = self.production("guess-bird-reel")
        for edit in (
            update(1, "photo", "c.jpg"),
            update(3, "search", "different bird"),
            update(2, "narration", "Listen"),
            update(1, "line", "An IJsvogel"),
            update(3, "title", "Woodpecker"),
            update(1, "text_position", "bottom"),
        ):
            self.edits = [edit]
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                revise(studio, "original", "Try", silent)
        self.render.assert_not_called()

    def test_community_winner_cannot_be_substituted(self):
        studio = self.production("photo-of-the-week")
        self.edits = [update(1, "photo", "b.jpg")]
        with self.assertRaises(ValueError):
            revise(studio, "original", "Try", silent)
        self.render.assert_not_called()

    def test_fauna_scene_text_requests_english_and_accepts_long_prompts(self):
        studio = self.production("country-spotlight")
        self.ask.side_effect = None
        self.ask.return_value = {"title": "Water", "line": "Watch the bank"}
        studio.material("text", 2, "x" * 32000, silent)
        self.assertIn("English", self.ask.call_args.args[1])
        with self.assertRaises(ValueError):
            studio.material("text", 2, "x" * 32001, silent)
        self.ask.assert_called_once()
