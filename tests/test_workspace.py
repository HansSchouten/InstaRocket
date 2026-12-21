"""Project and post lifecycle on disposable media, without AI or web access."""

import json
import tempfile
import unittest
from copy import deepcopy
from itertools import accumulate
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from instarocket.rendering.video import FPS
from instarocket.storage import digest, load, save
from instarocket.studio.editor import Studio
from instarocket.studio.workspace import Workspace

PLAN = "reel-20261220-120000-000000"
TRAVEL = "falcotravel"
MAP = "faunamap"
FRAMES = [60, 69, 90, 117, 131, 144, 167, 122]
ROLES = ["Opening", "Landschap", "Vogelsoort", "Detail", "Vlucht", "Nest", "Gedrag", "Vraag"]


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("instarocket.studio.editor.OUTPUT", self.root))
        for target in (
            "generation.codex.ask",
            "generation.codex.image",
            "generation.codex.check_login",
            "generation.media.find",
            "voice.synthesis.install",
        ):
            self.enterContext(patch("instarocket." + target, side_effect=AssertionError(target)))

        self.source = self.root / "japan"
        assets = self.source / "assets"
        assets.mkdir(parents=True)
        project = {
            "duration": 30,
            "prompt": "Vogelen in Japan",
            "mode": "hybrid",
            "max_extra_ai": 0,
            "music": None,
        }
        shots = []
        montage = []
        for index, frame in enumerate(accumulate(FRAMES[:-1], initial=0)):
            name = f"{index}.png"
            source = "ai" if index in (0, 7) else "web"
            Image.new("RGB", (24, 40), (15 * index, 100, 50)).save(assets / name)
            shots.append({"id": index + 1, "source": source})
            montage.append(
                {
                    "frame": frame,
                    "source": source,
                    "file": name,
                    "title": "Japan" if not index else f"Scène {index + 1}",
                    "line": "Test",
                }
            )
        save(self.source / "project.json", project)
        save(
            self.source / "storyboard.json",
            {"title": "Eerste plan", "mood": "calm", "scenes": shots},
        )
        save(self.source / "montage.json", montage)
        save(self.source / "sources.json", [{"file": shot["file"]} for shot in montage])
        save(
            self.source / "edit.json",
            {
                "caption": "Zie jij de kraanvogel?",
                "hashtags": ["#Japan"],
                "scenes": [{"focus_x": 50, "focus_y": 50}] * len(shots),
            },
        )
        (self.source / "reel.mp4").write_bytes(b"fixture")
        planned = self.root / PLAN
        planned.mkdir()
        save(planned / "project.json", project | {"prompt": "Vogelen in Peru"})
        save(planned / "storyboard.json", {"title": "Peru", "scenes": shots})
        self.workspace = self.reopen()
        self.idea = {
            "project_id": TRAVEL,
            "folder": "first",
            "prompt": "Vogelen in Colombia",
            "duration": 20,
            "mode": "web",
        }
        self.template = {
            "project_id": TRAVEL,
            "folder": "first",
            "post": "japan",
            "name": "Vogelen in Japan",
            "instructions": "Zacht ochtendlicht",
            "roles": ROLES,
            "duration": 30,
            "width": 1080,
            "height": 1920,
            "voice": "",
        }

    def reopen(self):
        return Workspace(self.root, ["japan"], [PLAN])

    def group(self, name, project_id=TRAVEL, days=None):
        return self.workspace.group_name(
            {"project_id": project_id, "name": name, "days": days or [], "default_type": ""}
        )["folder"]

    def test_v1_migration_keeps_ids_snapshots_and_an_exact_single_backup(self):
        ws = self.workspace
        key = ws.blueprint(self.template | {"name": "Vogelen op reis"})["type_id"]
        old_type = deepcopy(ws.types[key])
        del old_type["folder"]
        old_posts = deepcopy(ws.posts)
        old_posts[PLAN].update(
            folder="birds",
            status="ingepland",
            when="2029-01-03T19:00",
            blueprint=deepcopy(old_type),
        )
        legacy = {
            "projects": {"first": "Reizen", "birds": "Vogelreizen"},
            "posts": old_posts,
            "types": {key: old_type},
        }
        raw = json.dumps(legacy, ensure_ascii=False, indent=4).replace("\n", "\r\n").encode()
        ws.file.write_bytes(raw)
        backup = ws.file.with_name("workspace.v1.json")
        restored = self.reopen()
        self.assertEqual(backup.read_bytes(), raw)
        self.assertEqual(load(ws.file)["version"], 2)
        self.assertEqual(restored.default_project, TRAVEL)
        self.assertEqual(
            restored.projects,
            {TRAVEL: "FalcoTravel", MAP: "FaunaMap", "landrivals": "LandRivals"},
        )
        self.assertEqual(restored.posts, old_posts)
        self.assertEqual(restored.types[key], old_type | {"folder": "birds"})
        self.assertEqual(restored.groups["birds"]["default_type"], key)
        self.assertEqual(restored.groups["first"]["default_type"], "")
        self.assertTrue(
            all(g["project_id"] == TRAVEL and not g["days"] for g in restored.groups.values())
        )
        for project_id in (MAP, "landrivals"):
            view = restored.overview(project_id)
            for section in ("posts", "types", "groups"):
                self.assertEqual(view[section], [])
        self.assertEqual(self.reopen().data, restored.data)
        # A second conversion of an explicitly tagged v1 must not replace the first copy.
        save(ws.file, legacy | {"version": 1})
        self.assertEqual(self.reopen().data, restored.data)
        self.assertEqual(backup.read_bytes(), raw)

    def test_unknown_workspace_version_is_not_downgraded(self):
        path = self.workspace.file
        save(path, {"version": 99})
        with self.assertRaises(ValueError):
            self.reopen()
        self.assertEqual(load(path), {"version": 99})
        self.assertFalse(path.with_name("workspace.v1.json").exists())

    def test_import_only_once_and_move_without_changing_original_media(self):
        ws = self.workspace
        posts = {p["id"]: p for p in ws.overview()["posts"]}
        self.assertEqual(set(posts), {"japan", PLAN})
        self.assertEqual((posts["japan"]["title"], posts["japan"]["stage"]), ("Japan", "ready"))
        self.assertEqual((posts[PLAN]["title"], posts[PLAN]["stage"]), ("Peru", "plan"))
        self.assertTrue(all(p["status"] == "concept" for p in posts.values()))
        self.assertEqual(ws.groups["first"]["name"], "Algemeen")
        self.assertFalse(ws.file.with_name("workspace.v1.json").exists())
        project = ws.project_name({"name": "  Wilde   vogels "})["project_id"]
        self.assertEqual(ws.projects[project], "Wilde vogels")
        with self.assertRaises(ValueError):
            ws.project_name({"name": "WILDE VOGELS"})
        ws.project_name({"name": "Vogelreizen", "target_project": project})
        group = self.group("Reizen")
        update = {
            "project_id": TRAVEL,
            "post": "japan",
            "folder": group,
            "title": "Kraanvogels",
            "status": "ingepland",
            "when": "2028-02-29T16:30",
        }
        ws.metadata(update)
        ws = self.reopen()
        self.assertEqual(ws.projects[project], "Vogelreizen")
        for key in ("folder", "title", "status", "when"):
            self.assertEqual(ws.post("japan")[key], update[key])
        self.assertEqual(ws.post(PLAN)["folder"], "first")
        ws.metadata(update | {"status": "geplaatst"})
        self.assertEqual(self.reopen().post("japan")["status"], "geplaatst")
        ws.metadata(update | {"status": "concept"})
        self.assertEqual(self.reopen().post("japan")["when"], "")
        self.assertEqual((self.source / "reel.mp4").read_bytes(), b"fixture")
        self.assertEqual(load(self.source / "montage.json")[0]["title"], "Japan")

    def test_invalid_metadata_does_not_change_the_post(self):
        ws = self.workspace
        before = deepcopy(ws.post("japan"))
        cmd = {
            "project_id": TRAVEL,
            "post": "japan",
            "folder": "first",
            "title": "Nieuw",
            "status": "ingepland",
        }
        for fields in (
            {"when": "2027-02-29T08:00"},
            {"status": "online"},
            {"title": "  "},
            {"folder": "../missing"},
            {"when": "2027-10-25T25:30"},
        ):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                ws.metadata(cmd | fields)
        self.assertEqual(before, ws.post("japan"))
        self.assertEqual(before, self.reopen().post("japan"))

    def test_move_group_preserves_its_posts_schedule_and_blueprints(self):
        ws = self.workspace
        group = self.group("Vogelreizen", days=[6, 2, 2])
        conflict = self.group("Vogelreizen", MAP)
        key = ws.blueprint(self.template | {"folder": group})["type_id"]
        second = ws.blueprint(self.template | {"folder": group, "name": "Detail"})["type_id"]
        self.assertEqual(ws.groups[group]["default_type"], key)
        post = ws.idea(self.idea | {"folder": group, "type_id": key})["post"]
        before = ws.plan_input(post, TRAVEL)
        move = {
            "folder": group,
            "project_id": TRAVEL,
            "destination": MAP,
            "name": "VOGELREIZEN",
            "default_type": second,
        }
        with self.assertRaises(ValueError):
            ws.group_name(move)
        self.assertEqual(ws.groups[group]["project_id"], TRAVEL)
        self.assertEqual(
            ws.group_name(move | {"name": "Expedities"}), {"project_id": MAP, "folder": group}
        )
        ws = self.reopen()
        self.assertEqual(ws.groups[group]["days"], [2, 6])
        self.assertEqual(ws.groups[group]["default_type"], second)
        self.assertEqual(ws.plan_input(post, MAP), before)
        travel = ws.overview(TRAVEL)
        other = ws.overview(MAP)
        self.assertEqual({p["id"] for p in travel["posts"]}, {"japan", PLAN})
        self.assertEqual(travel["types"], [])
        self.assertEqual([p["id"] for p in other["posts"]], [post])
        self.assertEqual({t["id"] for t in other["types"]}, {key, second})
        self.assertEqual({g["id"] for g in other["groups"]}, {group, conflict})
        self.assertEqual(ws.types[key]["source_post"], "japan")
        # A new CLI import must not follow the original group to another app.
        ws.group_name(
            {"folder": "first", "project_id": TRAVEL, "destination": MAP, "name": "Reizen"}
        )
        imported = self.root / "later"
        imported.mkdir()
        save(imported / "project.json", {"duration": 12})
        save(imported / "storyboard.json", {"title": "Later"})
        ws = Workspace(self.root, ["japan"], [PLAN, "later"])
        self.assertEqual(ws.groups[ws.post("later", TRAVEL)["folder"]]["name"], "Algemeen")

    def test_project_and_group_scope_are_checked_before_writes(self):
        ws = self.workspace
        group = self.group("Vogelreizen")
        other = self.group("Vogelreizen", MAP)
        key = ws.blueprint(self.template)["type_id"]
        post = ws.idea(self.idea | {"type_id": key})["post"]
        rev = ws.overview()["types"][0]["revision_type"]
        change_type = self.template | {"type_id": key, "revision_type": rev}
        update = {"post": post, "title": "Anders", "status": "geplaatst"}
        before = deepcopy(ws.data)
        bad_commands = (
            (ws.group_name, {"project_id": MAP, "folder": group, "name": "Anders"}),
            (
                ws.group_name,
                {"project_id": TRAVEL, "folder": group, "name": "Vogels", "default_type": key},
            ),
            (ws.idea, self.idea | {"folder": group, "type_id": key}),
            (ws.idea, self.idea | {"folder": other}),
            (ws.idea, self.idea | {"project_id": MAP, "folder": other, "post": post}),
            (ws.blueprint, self.template | {"project_id": MAP, "folder": other}),
            (ws.blueprint, change_type | {"folder": group}),
            (ws.metadata, update | {"project_id": MAP, "folder": other}),
            (ws.metadata, update | {"project_id": TRAVEL, "folder": other}),
        )
        for action, command in bad_commands:
            with (
                self.subTest(action=action.__name__, folder=command["folder"]),
                self.assertRaises(ValueError),
            ):
                action(command)
        for read in (ws.post, ws.plan_input):
            with self.assertRaises(ValueError):
                read(post, MAP)
        self.assertEqual(ws.data, before)
        self.assertEqual(self.reopen().data, before)
        snapshot = deepcopy(ws.post(post)["blueprint"])
        ws.metadata(update | {"project_id": TRAVEL, "folder": group})
        self.assertEqual(self.reopen().post(post)["blueprint"], snapshot)

    def test_old_group_defaults_are_available_without_a_migration(self):
        path = self.workspace.file
        data = load(path)
        del data["groups"]["first"]["defaults"]
        save(path, data)
        ws = self.reopen()
        self.assertEqual(load(path), data)
        expected = {
            "width": 1080,
            "height": 1920,
            "duration": 30,
            "mode": "hybrid",
            "voice": "en_US-lessac-medium",
        }
        self.assertEqual(ws.overview()["groups"][0]["defaults"], expected)
        key = ws.idea({"folder": "first", "project_id": TRAVEL, "prompt": "Kraanvogels"})["post"]
        self.assertEqual({k: ws.post(key)[k] for k in expected}, expected)
        self.assertEqual(ws.post("japan")["voice"], "")

    def test_group_settings_are_scoped_and_allow_per_post_overrides(self):
        ws = self.workspace
        defaults = {
            "duration": 18,
            "width": 1920,
            "height": 1080,
            "mode": "ai",
            "voice": "nl_BE-nathalie-medium",
        }
        key = ws.group_name({"project_id": TRAVEL, "name": "Expeditie", "defaults": defaults})[
            "folder"
        ]
        other = self.group("Expeditie", MAP)
        update = {"project_id": TRAVEL, "folder": key, "name": "Expedities"}
        ws.group_name(update)
        self.assertEqual(self.reopen().groups[key]["defaults"], defaults)
        ws.group_name(update | {"defaults": {"duration": 29}})
        ws = self.reopen()
        self.assertEqual(ws.groups[key]["defaults"], defaults | {"duration": 29})
        self.assertEqual(ws.groups[other]["defaults"]["duration"], 30)
        free = {"project_id": TRAVEL, "folder": key, "prompt": "Vogelen in Panama"}
        post = ws.idea(free | {"voice": "", "width": 1080, "mode": "web"})["post"]
        spec = ws.plan_input(post)
        self.assertEqual((spec["width"], spec["height"], spec["duration"]), (1080, 1080, 29))
        self.assertEqual((spec["voice"], spec["mode"]), ("", "web"))
        self.assertEqual(ws.groups[key]["defaults"], defaults | {"duration": 29})
        bp = ws.blueprint(self.template | {"folder": key})["type_id"]
        typed = ws.idea(free | {"type_id": bp, "duration": 12, "voice": "nl_NL-pim-medium"})["post"]
        spec = ws.plan_input(typed)
        self.assertEqual((spec["duration"], spec["width"], spec["height"]), (30, 1080, 1920))
        self.assertEqual((spec["voice"], spec["mode"]), ("", "hybrid"))

    def test_invalid_or_foreign_group_defaults_do_not_change_settings(self):
        ws = self.workspace
        group = self.group("Reizen")
        before = deepcopy(ws.data)
        cmd = {"project_id": TRAVEL, "folder": group, "name": "Anders"}
        for defaults in (
            {"duration": 0},
            {"width": 1281},
            {"height": 288},
            {"mode": "invalid"},
            {"voice": "unknown"},
            ["web"],
        ):
            with self.subTest(defaults=defaults), self.assertRaises(ValueError):
                ws.group_name(cmd | {"defaults": defaults})
        with self.assertRaises(ValueError):
            ws.group_name(cmd | {"project_id": MAP, "defaults": {"duration": 12}})
        self.assertEqual(ws.data, before)
        self.assertEqual(self.reopen().data, before)

    def test_weekday_changes_only_one_day_for_the_selected_project(self):
        ws = self.workspace
        a = self.group("Vogels", days=[0, 3])
        b = self.group("Bossen", days=[1, 6])
        other = self.group("Vogels", MAP, [0, 5])
        command = {"project_id": TRAVEL, "day": 0, "folders": [b, "first"]}
        self.assertEqual(ws.weekday(command), {"day": 0})
        ws = self.reopen()
        self.assertEqual(ws.groups["first"]["days"], [0])
        self.assertEqual(ws.groups[a]["days"], [3])
        self.assertEqual(ws.groups[b]["days"], [0, 1, 6])
        self.assertEqual(ws.groups[other]["days"], [0, 5])
        before = deepcopy(ws.data)
        for fields in (
            {"day": -1},
            {"day": 7},
            {"day": False},
            {"day": 6.0},
            {"folders": [a, other]},
            {"folders": "first"},
            {"project_id": "missing"},
        ):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                ws.weekday(command | fields)
        self.assertEqual(ws.data, before)
        self.assertEqual(self.reopen().data, before)
        ws.weekday(command | {"folders": []})
        self.assertEqual(ws.groups["first"]["days"], [])
        self.assertEqual(ws.groups[b]["days"], [1, 6])
        self.assertEqual(ws.groups[other]["days"], [0, 5])

    def test_ideas_and_variants_do_not_start_production(self):
        ws = self.workspace
        first = ws.idea(self.idea)["post"]
        second = ws.idea(self.idea | {"prompt": "Vogelen in de Andes"})["post"]
        self.assertNotEqual(first, second)
        self.assertEqual(ws.post(first)["status"], "concept")
        self.assertEqual(ws.post(first)["title"], "Vogelen in Colombia")
        ws.idea(self.idea | {"post": second, "prompt": "Vogelen in Ecuador", "title": "Ecuador"})
        ws = self.reopen()
        self.assertEqual(ws.plan_input(first)["prompt"], "Vogelen in Colombia")
        self.assertEqual(ws.plan_input(second)["prompt"], "Vogelen in Ecuador")
        self.assertEqual(ws.plan_input(second)["mode"], "web")
        self.assertIsNone(ws.plan_input(second)["blueprint"])
        for post in (first, second):
            self.assertEqual(ws.stage(post), "idea")
            self.assertFalse((self.root / post).exists())
        for post in ("japan", PLAN):
            with self.subTest(post=post):
                with self.assertRaises(ValueError):
                    ws.idea(self.idea | {"post": post})
                with self.assertRaises(ValueError):
                    ws.plan_input(post)

    def test_blueprint_changes_apply_only_to_future_posts(self):
        ws = self.workspace
        studio = Studio("japan")
        draft = studio.draft()
        draft["scenes"][1]["motion"] = "in"
        studio.store(draft, digest(studio.defaults()))
        key = ws.blueprint(self.template | {"snapshot": digest(draft)})["type_id"]
        first = ws.idea(self.idea | {"type_id": key})["post"]
        original = deepcopy(ws.plan_input(first))
        self.assertEqual(original["duration"], 30)
        self.assertEqual(original["mode"], "hybrid")
        self.assertEqual(original["max_extra_ai"], 0)
        self.assertEqual(original["blueprint"]["scenes"][1]["motion"], "in")
        self.assertEqual([s["role"] for s in original["blueprint"]["scenes"]], ROLES)
        change = self.template | {
            "type_id": key,
            "revision_type": ws.overview()["types"][0]["revision_type"],
            "name": "Vogelen",
            "duration": 24,
            "width": 1920,
            "height": 1080,
            "voice": "nl_NL-pim-medium",
            "roles": ["Nieuwe opening", *ROLES[1:]],
        }
        ws.blueprint(change)
        ws = self.reopen()
        ws.idea(self.idea | {"post": first, "type_id": key, "title": "Kolibries"})
        self.assertEqual(ws.plan_input(first), original)
        second = ws.idea(self.idea | {"type_id": key, "prompt": "Vogelen in Panama"})["post"]
        spec = ws.plan_input(second)
        self.assertEqual((spec["duration"], spec["width"], spec["height"]), (24, 1920, 1080))
        self.assertEqual(spec["voice"], "nl_NL-pim-medium")
        self.assertEqual(spec["blueprint"]["scenes"][0]["role"], "Nieuwe opening")
        frames = [s["frames"] for s in spec["blueprint"]["scenes"]]
        self.assertEqual(min(frames), 2 * FPS)
        self.assertEqual(sum(frames), 24 * FPS)
        self.assertEqual(self.reopen().plan_input(first), original)
        self.assertEqual(studio.draft(), draft)

    def test_shortest_valid_duration_and_restore_original_weights(self):
        ws = self.workspace
        with self.assertRaises(ValueError):
            ws.blueprint(self.template | {"duration": 15})
        self.assertEqual(self.reopen().types, {})
        key = ws.blueprint(self.template | {"duration": 16})["type_id"]
        self.assertEqual([s["frames"] for s in ws.types[key]["scenes"]], [2 * FPS] * 8)
        for duration in (19, 53, 30):
            revision = ws.overview()["types"][0]["revision_type"]
            ws.blueprint(
                self.template | {"type_id": key, "revision_type": revision, "duration": duration}
            )
            frames = [s["frames"] for s in ws.types[key]["scenes"]]
            self.assertGreaterEqual(min(frames), 2 * FPS)
            self.assertEqual(sum(frames), duration * FPS)
        self.assertEqual(frames, FRAMES)

    def test_reject_stale_source_draft_and_stale_blueprint_revision(self):
        ws = self.workspace
        studio = Studio("japan")
        draft = studio.draft()
        snapshot = digest(draft)
        draft["scenes"][0]["motion"] = "out"
        studio.store(draft, snapshot)
        with self.assertRaises(ValueError):
            ws.blueprint(self.template | {"snapshot": snapshot})
        key = ws.blueprint(self.template | {"version": "original", "snapshot": snapshot})["type_id"]
        self.assertEqual(ws.types[key]["scenes"][0]["motion"], "auto")
        revision = ws.overview()["types"][0]["revision_type"]
        change = self.template | {"type_id": key, "revision_type": revision}
        ws.blueprint(change | {"duration": 27})
        with self.assertRaises(ValueError):
            self.reopen().blueprint(change | {"duration": 49})
        self.assertEqual(self.reopen().types[key]["duration"], 27)

    def test_bad_idea_parameters_are_rejected_before_creation(self):
        ws = self.workspace
        for fields in (
            {"duration": 11},
            {"duration": 61},
            {"duration": 30.0},
            {"duration": True},
            {"duration": "30"},
            {"width": 1081},
            {"width": 32},
            {"height": 1920.0},
            {"width": 2160, "height": 2160},
            {"mode": "other"},
            {"voice": "unknown"},
            {"prompt": "  "},
            {"prompt": "x" * 32001},
            {"type_id": "missing"},
            {"folder": "missing"},
        ):
            with self.subTest(key=next(iter(fields))), self.assertRaises(ValueError):
                ws.idea(self.idea | fields)
        self.assertEqual(set(self.reopen().posts), {"japan", PLAN})


if __name__ == "__main__":
    unittest.main()
