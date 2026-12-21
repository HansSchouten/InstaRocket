"""Studio regressions use a disposable project and never call Codex or a photo provider."""

import base64
import tempfile
import threading
import unittest
import zipfile
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from instarocket.storage import digest, load, save
from instarocket.studio import dashboard, editor
from instarocket.studio.dashboard import Jobs, build_task, payload, usage
from instarocket.studio.editor import Studio, asset, production_names


def picture(colour):
    buf = BytesIO()
    Image.new("RGB", (240, 340), colour).save(buf, "PNG")
    return buf.getvalue()


def silent(message):
    pass


class StudioTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for module in (editor, dashboard):
            self.enterContext(patch.object(module, "OUTPUT", root))
        self.base = root / "japan"
        assets = self.base / "assets"
        assets.mkdir(parents=True)
        save(self.base / "project.json", {"duration": 12, "model": "gpt-6.3-astra", "music": None})
        save(self.base / "storyboard.json", {"title": "Japan", "scenes": [{}, {}]})
        save(
            self.base / "edit.json",
            {
                "scenes": [{"focus_x": 50, "focus_y": 50, "line": "oude tekst"}] * 2,
                "caption": "Hallo",
                "hashtags": ["#Japan"],
            },
        )
        save(
            self.base / "montage.json",
            [
                {"file": "a.png", "title": "Tokyo", "line": "Nacht", "source": "ai", "frame": 0},
                {"file": "b.png", "title": "Kyoto", "line": "Dag", "source": "web", "frame": 181},
            ],
        )
        save(
            self.base / "sources.json",
            [
                {"file": "a.png"},
                {
                    "file": "b.png",
                    "title": "Pagode",
                    "author": "Test",
                    "license": "CC BY",
                    "license_url": "https://example.org/license",
                    "page": "https://example.org/photo",
                },
            ],
        )
        (assets / "a.png").write_bytes(picture("blue"))
        (assets / "b.png").write_bytes(picture("red"))
        (self.base / "reel.mp4").write_bytes(b"original")
        self.studio = Studio("japan")

    def test_local_draft_uses_reviewed_copy_and_rejects_stale_saves(self):
        self.assertEqual(production_names(), ["japan"])
        original = self.studio.draft()
        self.assertEqual(original["scenes"][1]["line"], "Dag")
        self.assertEqual([s["frames"] for s in original["scenes"]], [181, 179])
        newer = deepcopy(original)
        newer["scenes"][1]["line"] = "De Yasaka-pagode"
        revision = self.studio.store(newer, digest(original))
        self.assertEqual(self.studio.draft(), newer)
        self.assertEqual(self.studio.defaults(), original)
        self.assertEqual(self.studio.store(newer, digest(original)), revision)
        with self.assertRaisesRegex(ValueError, "ander venster"):
            self.studio.store(original, digest(original))
        self.assertEqual(self.studio.draft(), newer)

    def test_invalid_edits_and_paths_are_rejected(self):
        for field, value in (
            ("uid", 2),
            ("frames", 180),
            ("focus_x", 101),
            ("motion", "x"),
            ("title", "x" * 44),
            ("line", "a\nb"),
            ("file", "../secret.jpg"),
        ):
            with self.subTest(field=field), self.assertRaises(ValueError):
                draft = self.studio.draft()
                draft["scenes"][0][field] = value
                self.studio.store(draft, digest(self.studio.draft()))
        with self.assertRaises(ValueError):
            asset(self.base, "../secret.jpg")
        with self.assertRaises(ValueError):
            Studio("..")
        self.assertFalse(self.studio.path.exists())

    def test_upload_and_render_do_not_call_ai_or_any_provider(self):
        draft = self.studio.draft()
        raw = base64.b64encode(picture("green"))

        def render(log, project, board, scenes):
            self.assertEqual(scenes[0]["source"], "web")
            self.assertEqual(scenes[1]["source"], "upload")
            self.assertEqual(scenes[1]["motion"], "still")
            self.assertEqual(scenes[1]["id"], 2)
            (log.root / "reel.mp4").write_bytes(b"new")
            (log.root / "cover.jpg").write_bytes(b"cover")

        with (
            patch("instarocket.generation.codex.ask", side_effect=AssertionError),
            patch("instarocket.generation.codex.image", side_effect=AssertionError),
            patch("instarocket.generation.media.find", side_effect=AssertionError),
            patch("instarocket.studio.editor.render", side_effect=render) as renderer,
        ):
            filename = self.studio.upload(1, raw)
            self.assertEqual(filename, self.studio.upload(1, raw))
            draft["scenes"][0].update(file=filename, motion="still")
            draft["scenes"].reverse()
            first = self.studio.render_copy(draft, silent)
            second = self.studio.render_copy(draft, silent)
            renderer.assert_called_once()
        self.assertEqual(first["version"], second["version"])
        self.assertTrue(second["cached"])
        self.assertEqual(first["tokens"], 0)
        self.assertEqual((self.base / "reel.mp4").read_bytes(), b"original")
        root = self.studio.version(first["version"])
        with zipfile.ZipFile(root / "publicatie.zip") as archive:
            self.assertEqual(sorted(archive.namelist()), ["cover.jpg", "post.txt", "reel.mp4"])
            self.assertIn("01 · Pagode", archive.read("post.txt").decode())
        self.assertEqual(sum(r["total_tokens"] for r in usage(self.studio)), 0)

    def test_missing_image_cannot_trigger_automatic_generation(self):
        (self.base / "assets" / "b.png").unlink()
        with (
            patch("instarocket.generation.codex.image", side_effect=AssertionError),
            patch("instarocket.generation.media.find", side_effect=AssertionError),
            self.assertRaisesRegex(ValueError, "ontbreekt"),
        ):
            self.studio.render_copy(self.studio.draft(), silent)
        self.assertEqual(self.studio.versions(), [])

    def test_single_ai_request_reused_even_after_reopening(self):
        def generate(log, prompt, path):
            log.event("prompt", text=prompt)
            log.usage({"input_tokens": 100, "cached_input_tokens": 50, "output_tokens": 10})
            path.write_bytes(picture("yellow"))
            log.event("response", text="Klaar")

        with patch("instarocket.generation.codex.image", side_effect=generate) as image:
            result = self.studio.material("image", 2, " Pagode ", silent)
            again = Studio("japan").material("image", 2, "Pagode", silent)
            image.assert_called_once()
            self.assertEqual(result["tokens"], 110)
            self.assertEqual(again["files"], result["files"])
            self.assertTrue(again["cached"])
            self.assertEqual(again["tokens"], 0)
        self.assertEqual([e["text"] for e in usage(self.studio)[0]["events"]], ["Pagode", "Klaar"])
        self.assertEqual(len(self.studio.extras()), 1)

    def test_search_does_not_use_codex_and_keeps_source(self):
        def search(log, shot, used):
            self.assertEqual(shot["query"], "Ninenzaka Kyoto")
            self.assertEqual(shot["alternate"], "Kyoto")
            (log.root / "assets" / "result.jpg").write_bytes(picture("purple"))
            return [load(self.base / "sources.json")[1] | {"file": "result.jpg"}]

        with (
            patch("instarocket.generation.codex.ask", side_effect=AssertionError),
            patch("instarocket.generation.codex.image", side_effect=AssertionError),
            patch("instarocket.generation.media.find", side_effect=search) as find,
        ):
            result = self.studio.material("search", 2, "Ninenzaka Kyoto", silent)
            self.studio.material("search", 2, "Ninenzaka Kyoto", silent)
            find.assert_called_once()
        self.assertEqual(result["tokens"], 0)
        self.assertEqual(self.studio.library()[result["files"][0]]["license"], "CC BY")

    def test_resume_keeps_zero_extra_images_and_only_updates_missing_shots(self):
        project = self.base.parent / "reel-20261220-120000-000000"
        assets = project / "assets"
        assets.mkdir(parents=True)
        save(project / "project.json", {"mode": "hybrid", "max_extra_ai": 0})
        shots = [
            {"id": 1, "source": "ai", "image_prompt": "Fuji"},
            {"id": 2, "source": "web", "query": "Kyoto"},
            {"id": 3, "source": "web", "query": "Osaka"},
        ]
        save(project / "storyboard.json", {"title": "Japan", "scenes": shots})
        (assets / "01.png").write_bytes(picture("orange"))
        (assets / "02.png").write_bytes(picture("grey"))
        save(assets / "02-choices.json", [{"file": "02.png"}])
        save(assets / "03-choices.json", [{"file": "missing.png"}])
        with patch("instarocket.studio.dashboard.soundtrack", return_value=""):
            plan = payload("japan", Jobs())["plans"][0]
        self.assertEqual(plan["extra"], 0)
        self.assertEqual([bool(s["existing"]) for s in plan["scenes"]], [True, True, False])
        cmd = {"plan": project.name, "descriptions": ["ignored", "ignored", "Umeda"], "extra": 0}
        with patch("instarocket.studio.dashboard.subprocess.Popen") as popen:
            process = popen.return_value.__enter__.return_value
            process.stdout = iter([])
            process.wait.return_value = 0
            build_task(cmd, silent)
            self.assertEqual(popen.call_args.args[0][-2:], ["--max-extra-ai", "0"])
        updated = load(project / "storyboard.json")["scenes"]
        self.assertEqual(updated[:2], shots[:2])
        self.assertEqual(updated[2]["query"], "Umeda")

    def test_job_deduplication_and_small_status_updates(self):
        jobs = Jobs()
        release = threading.Event()
        self.addCleanup(release.set)
        cmd = {"id": "once", "action": "image", "project": "japan"}
        jobs.launch(cmd, lambda progress: release.wait(5))
        jobs.launch(cmd, lambda progress: self.fail("duplicate"))
        with self.assertRaisesRegex(ValueError, "al een taak"):
            jobs.launch(cmd | {"id": "two"}, lambda progress: None)
        status = payload("japan", jobs, poll=True)
        self.assertEqual(set(status), {"job", "delta"})
        self.assertTrue(status["job"]["running"])
        release.set()


if __name__ == "__main__":
    unittest.main()
