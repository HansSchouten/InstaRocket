"""Dashboard project boundaries, using only a disposable legacy workspace."""

import tempfile
import unittest
from itertools import count
from pathlib import Path
from unittest.mock import patch

from instarocket.storage import save
from instarocket.studio import dashboard, editor

PLAN = "reel-20261220-120000-000000"


def seed_legacy_workspace(root):
    settings = {
        "duration": 12,
        "width": 1080,
        "height": 1920,
        "voice": "",
        "mode": "hybrid",
    }
    shots = [{"id": 1, "source": "ai"}, {"id": 2, "source": "web"}]
    posts = {}
    for key, title in (("japan", "Japan"), (PLAN, "Peru")):
        folder = root / key
        folder.mkdir()
        save(folder / "project.json", {**settings, "prompt": title, "max_extra_ai": 0})
        save(folder / "storyboard.json", {"title": title, "scenes": shots})
        posts[key] = {
            **settings,
            "id": key,
            "folder": "first",
            "title": title,
            "status": "concept",
            "when": "",
            "prompt": title,
            "blueprint": None,
            "created": key,
        }

    japan = root / "japan"
    assets = japan / "assets"
    assets.mkdir()
    montage = []
    for shot, title, frame in zip(shots, ("Fuji", "Kyoto"), (0, 180), strict=True):
        filename = title + ".png"
        (assets / filename).write_bytes(b"fixture")
        montage.append({**shot, "title": title, "line": "", "file": filename, "frame": frame})
    save(japan / "montage.json", montage)
    save(japan / "sources.json", [{"file": shot["file"]} for shot in montage])
    save(
        japan / "edit.json",
        {
            "caption": "Ontdek Japan",
            "hashtags": ["#Japan"],
            "scenes": [{"focus_x": 50, "focus_y": 50}] * 2,
        },
    )
    (japan / "reel.mp4").write_bytes(b"fixture")
    (root / "studio").mkdir()
    save(
        root / "studio" / "workspace.json",
        {
            "projects": {"first": "Reizen"},
            "posts": posts,
            "types": {
                "trip": {**settings, "id": "trip", "name": "Citytrip", "source_post": "japan"}
            },
        },
    )


class ProjectScopeTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for module in (dashboard, editor):
            self.enterContext(patch.object(module, "OUTPUT", self.root))
        seed_legacy_workspace(self.root)
        self.ids = count()
        self.jobs = dashboard.Jobs()
        self.enterContext(patch.object(self.jobs, "launch", side_effect=AssertionError("job")))
        for target in (
            "generation.codex.check_login",
            "generation.codex.ask",
            "generation.codex.image",
            "generation.media.find",
            "voice.synthesis.install",
        ):
            self.enterContext(patch(f"instarocket.{target}", side_effect=AssertionError(target)))
        self.images = self.enterContext(
            patch.object(dashboard, "contact_image", return_value="photo")
        )
        self.audio = self.enterContext(patch.object(dashboard, "soundtrack", return_value="audio"))

    def command(self, action, project_id, **fields):
        cmd = {"action": action, "id": str(next(self.ids)), "project_id": project_id, "project": ""}
        return dashboard.command(cmd | fields, self.jobs)

    def test_default_project_has_legacy_post_storyboard_and_blueprint(self):
        home = dashboard.payload("", self.jobs)
        workspace = home["workspace"]
        self.assertEqual(workspace["project_id"], "falcotravel")
        self.assertEqual(
            workspace["projects"],
            {"falcotravel": "FalcoTravel", "faunamap": "FaunaMap", "landrivals": "LandRivals"},
        )
        self.assertEqual([(g["id"], g["name"]) for g in workspace["groups"]], [("first", "Reizen")])
        self.assertEqual([bp["id"] for bp in workspace["types"]], ["trip"])
        posts = {p["id"]: p for p in workspace["posts"]}
        self.assertEqual(set(posts), {"japan", PLAN})
        self.assertEqual(posts["japan"]["photos"], ["photo", "photo"])
        self.assertEqual(home["project"], "")
        self.assertEqual(home["projects"], ["japan"])
        self.assertEqual([p["name"] for p in home["plans"]], [PLAN])
        self.command("open", "falcotravel", project="japan")
        editor = dashboard.payload("japan", self.jobs, project_id="falcotravel")
        self.assertEqual(editor["project"], "japan")
        self.assertEqual(set(editor["library"]), {"Fuji.png", "Kyoto.png"})
        self.assertEqual(editor["audio"], "audio")

    def test_home_selects_the_same_project_as_a_fresh_session(self):
        start = dashboard.payload(None, self.jobs)
        for project_id in ("faunamap", "falcotravel"):
            result = self.command("home", project_id)
            self.assertEqual(result, {"project_id": start["workspace"]["project_id"]})

    def test_switch_ignores_stale_selection_and_does_not_load_foreign_media(self):
        active = "falcotravel"
        for target in ("faunamap", "landrivals"):
            result = self.command("switch_project", active, target_project=target)
            active = result["project_id"]
            self.assertEqual(active, target)
            data = dashboard.payload("japan", self.jobs, project_id=active)
            self.assertEqual(data["workspace"]["project_id"], target)
            for key in ("groups", "posts", "types"):
                self.assertEqual(data["workspace"][key], [])
            self.assertEqual(data["project"], "")
            self.assertEqual(data["projects"], [])
            self.assertEqual(data["plans"], [])
            self.assertTrue({"draft", "library", "audio", "shots", "usage"}.isdisjoint(data))
        self.audio.assert_not_called()
        self.images.assert_not_called()
        self.command("switch_project", active, target_project="falcotravel")
        self.assertEqual(
            dashboard.payload("", self.jobs, project_id="falcotravel")["projects"], ["japan"]
        )
        with self.assertRaises(ValueError):
            self.command("switch_project", "falcotravel", target_project="missing")

    def test_foreign_commands_rejected_before_save_or_work(self):
        own = dashboard.payload("japan", self.jobs, project_id="falcotravel")
        changes = {
            "project": "japan",
            "draft": own["draft"] | {"caption": "Andere tekst"},
            "revision": own["revision"],
        }
        for action, fields in (
            ("open", {"project": "japan"}),
            ("video", {"project": "japan", "version": "original"}),
            ("save", changes),
            ("render", changes),
            ("build", {"plan": PLAN, "descriptions": ["Lima", "Cusco"], "extra": 0}),
        ):
            with self.subTest(action=action), self.assertRaises(ValueError):
                self.command(action, "faunamap", **fields)
        self.assertFalse((self.root / "studio" / "japan" / "draft.json").exists())
        self.command("save", "falcotravel", **changes)
        reopened = dashboard.payload("japan", self.jobs, project_id="falcotravel")
        self.assertEqual(reopened["draft"]["caption"], "Andere tekst")

    def test_new_project_and_group_do_not_change_other_projects(self):
        created = self.command("project_name", "falcotravel", target_project="", name="Natuurfilm")
        key = created["project_id"]
        group = self.command("group_name", key, folder="", name="Vogels", days=[], default_type="")
        workspace = dashboard.payload("", self.jobs, project_id=key)["workspace"]
        self.assertEqual(workspace["projects"][key], "Natuurfilm")
        self.assertEqual([g["id"] for g in workspace["groups"]], [group["folder"]])
        self.assertEqual(workspace["posts"], [])
        other = dashboard.payload("", self.jobs, project_id="falcotravel")["workspace"]
        self.assertEqual([g["id"] for g in other["groups"]], ["first"])

    def test_moving_group_changes_scope_of_media_and_pending_plans(self):
        self.command(
            "group_name",
            "falcotravel",
            folder="first",
            name="Reizen",
            days=[],
            default_type="trip",
            destination="faunamap",
        )
        old = dashboard.payload("japan", self.jobs, project_id="falcotravel")
        self.assertEqual(old["project"], "")
        self.assertEqual(old["projects"], [])
        self.assertEqual(old["plans"], [])
        self.assertEqual(old["workspace"]["types"], [])
        self.images.assert_not_called()
        self.command("open", "faunamap", project="japan")
        moved = dashboard.payload("japan", self.jobs, project_id="faunamap")
        self.assertEqual(moved["project"], "japan")
        self.assertEqual(moved["projects"], ["japan"])
        self.assertEqual([p["name"] for p in moved["plans"]], [PLAN])
        self.assertEqual([bp["id"] for bp in moved["workspace"]["types"]], ["trip"])
        self.assertEqual(set(moved["library"]), {"Fuji.png", "Kyoto.png"})


if __name__ == "__main__":
    unittest.main()
