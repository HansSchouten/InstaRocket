"""Version commands through the dashboard, with local fixtures and a paused queue."""

import tempfile
import unittest
from itertools import count
from pathlib import Path
from unittest.mock import patch

from instarocket.storage import digest, load, save
from instarocket.studio import dashboard, editor

if __package__:
    from .test_project_scope import seed_legacy_workspace
else:
    from test_project_scope import seed_legacy_workspace


class VersionDashboardTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for module in (dashboard, editor):
            self.enterContext(patch.object(module, "OUTPUT", root))
        seed_legacy_workspace(root)
        project = root / "japan" / "project.json"
        save(project, load(project) | {"model": "gpt-6.3-astra"})
        sources = root / "japan" / "sources.json"
        photos = load(sources)
        photos[1].update(
            title="Kyoto",
            page="https://example.invalid",
            author="Test",
            license="CC0",
            license_url="",
        )
        save(sources, photos)
        self.ids = count()
        self.jobs = dashboard.Jobs()
        self.launch = self.enterContext(patch.object(self.jobs, "launch"))
        for target in (
            "generation.codex.check_login",
            "generation.codex.image",
            "generation.media.find",
            "voice.synthesis.install",
        ):
            self.enterContext(patch(f"instarocket.{target}", side_effect=AssertionError(target)))
        self.ask = self.enterContext(patch("instarocket.generation.codex.ask"))
        self.enterContext(patch("instarocket.studio.editor.render", side_effect=self.render))
        self.enterContext(
            patch.object(dashboard, "contact_image", side_effect=lambda p, **kw: p.name)
        )
        self.enterContext(patch.object(dashboard, "soundtrack", return_value="audio"))

    @staticmethod
    def render(log, project, board, scenes):
        (log.root / "reel.mp4").write_bytes(b"fixture")
        (log.root / "cover.jpg").write_bytes(b"cover")

    def command(self, action, **fields):
        cmd = {
            "action": action,
            "id": str(next(self.ids)),
            "project_id": "falcotravel",
            "project": "japan",
        }
        return dashboard.command(cmd | fields, self.jobs)

    def editor(self):
        return dashboard.payload("japan", self.jobs, project_id="falcotravel")

    def overview_post(self):
        home = dashboard.payload("", self.jobs, project_id="falcotravel")
        return next(p for p in home["workspace"]["posts"] if p["id"] == "japan")

    def finish_revision(self, title, photo=None):
        edits = [{"scene": 1, "field": "title", "value": title}]
        if photo:
            edits.append({"scene": 1, "field": "photo", "value": photo})
        self.ask.return_value = {"edits": edits, "reason": ""}
        return dashboard.run_job(self.launch.call_args.args[0], lambda msg: None)["version"]

    def test_revision_freezes_submitted_draft_until_worker_starts(self):
        editor = self.editor()
        submitted = editor["draft"] | {"caption": "Bij het aanvragen"}
        result = self.command(
            "revise",
            version="draft",
            prompt="  Pas de titel aan  ",
            draft=submitted,
            revision=editor["revision"],
        )
        self.assertEqual(result, {"post": "japan"})
        self.launch.assert_called_once()
        task = self.launch.call_args.args[0]
        self.assertEqual(task["draft"], submitted)
        self.assertEqual(task["prompt"], "Pas de titel aan")
        self.assertEqual(task["project_id"], "falcotravel")
        self.assertEqual(task["version"], "draft")
        later = submitted | {"caption": "Tussentijds aangepast"}
        self.command("save", draft=later, revision=digest(submitted))
        version = self.finish_revision("Japan in de lente")
        loaded = self.command("load_version", version=version)["selected_draft"]
        self.assertEqual(loaded["caption"], submitted["caption"])
        self.assertEqual(loaded["scenes"][0]["title"], "Japan in de lente")
        reopened = self.editor()
        self.assertEqual(reopened["draft"], later)
        self.assertEqual(reopened["revision"], digest(later))
        meta = reopened["snapshots"][version]
        self.assertEqual(meta["snapshot"], digest(loaded))
        self.assertEqual(meta["base_version"], "draft")
        self.assertEqual(meta["prompt"], "Pas de titel aan")

    def test_final_persists_in_overview_and_editor_after_newer_render(self):
        before = self.editor()
        self.assertEqual(self.command("final", version="original")["final"], "original")
        self.command("revise", version="original", prompt="Andere opening")
        self.assertNotIn("draft", self.launch.call_args.args[0])
        first = self.finish_revision("Onderweg", "Kyoto.png")
        self.assertEqual(self.overview_post()["version"], "original")
        self.assertEqual(self.command("final", version=first), {"post": "japan", "final": first})
        self.command(
            "revise",
            version=first,
            prompt="Korter en gebruik Fuji",
            draft=before["draft"] | {"caption": "Negeer dit"},
        )
        self.assertNotIn("draft", self.launch.call_args.args[0])
        newer = self.finish_revision("Op reis", "Fuji.png")
        editor = self.editor()
        self.assertEqual(editor["versions"], [newer, first])
        self.assertEqual(editor["final"], first)
        self.assertEqual(editor["draft"], before["draft"])
        self.assertEqual(editor["snapshots"][newer]["base_version"], first)
        post = self.overview_post()
        self.assertEqual(post["versions"], [newer, first, "original"])
        self.assertEqual((post["version"], post["final"]), (first, first))
        self.assertEqual(post["photos"][0], "Kyoto.png")
        self.assertEqual(
            post["history"][newer], {"base_version": first, "prompt": "Korter en gebruik Fuji"}
        )
        for version, title in (("original", "Fuji"), (first, "Onderweg"), (newer, "Op reis")):
            loaded = self.command("load_version", version=version)["selected_draft"]
            self.assertEqual(loaded["scenes"][0]["title"], title)
            self.assertEqual(loaded["caption"], before["draft"]["caption"])
        self.assertEqual(self.editor()["draft"], before["draft"])
        self.assertEqual(self.command("final", version="")["final"], "")
        automatic = self.overview_post()
        self.assertEqual(automatic["version"], newer)
        self.assertEqual(automatic["photos"][0], "Fuji.png")

    def test_commands_cannot_read_or_change_a_different_project(self):
        editor = self.editor()
        for action, fields in (
            ("load_version", {"version": "original"}),
            ("final", {"version": "original"}),
            (
                "revise",
                {
                    "version": "draft",
                    "prompt": "Anders",
                    "revision": editor["revision"],
                    "draft": editor["draft"] | {"caption": "Onbevoegd"},
                },
            ),
        ):
            with self.subTest(action=action), self.assertRaises(ValueError):
                self.command(action, project_id="faunamap", **fields)
        self.launch.assert_not_called()
        self.assertEqual(self.editor()["final"], "")
        self.assertEqual(self.editor()["draft"], editor["draft"])
        foreign = dashboard.payload("japan", self.jobs, project_id="faunamap")
        self.assertTrue({"draft", "snapshots", "versions", "final"}.isdisjoint(foreign))

    def test_invalid_requests_do_not_queue_work_or_replace_final(self):
        self.command("final", version="original")
        for action, fields in (
            ("final", {"version": "draft"}),
            ("load_version", {"version": "missing"}),
            ("revise", {"version": "missing", "prompt": "Titel aanpassen"}),
            ("revise", {"version": "draft", "prompt": "   "}),
            ("revise", {"version": "draft", "prompt": "x" * 32001}),
            (
                "revise",
                {
                    "version": "draft",
                    "prompt": "Anders",
                    "revision": "stale",
                    "draft": self.editor()["draft"] | {"caption": "Oud"},
                },
            ),
        ):
            with (
                self.subTest(action=action, version=fields["version"]),
                self.assertRaises(ValueError),
            ):
                self.command(action, **fields)
        self.launch.assert_not_called()
        self.ask.assert_not_called()
        self.assertEqual(self.editor()["final"], "original")
        self.assertEqual(self.editor()["draft"]["caption"], "Ontdek Japan")


if __name__ == "__main__":
    unittest.main()
