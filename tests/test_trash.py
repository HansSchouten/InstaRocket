"""Reversible post removal, including media discovery, stale clients and queue work."""

import tempfile
import threading
import time
import unittest
from datetime import UTC, datetime, timedelta
from itertools import count
from pathlib import Path
from unittest.mock import patch

from instarocket.storage import load, save
from instarocket.studio import dashboard, editor, trash
from instarocket.studio.workspace import Workspace

if __package__:
    from .test_project_scope import PLAN, seed_legacy_workspace
else:
    from test_project_scope import PLAN, seed_legacy_workspace


TRAVEL = "falcotravel"
FAUNA = "faunamap"


class TrashTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for module in (dashboard, editor):
            self.enterContext(patch.object(module, "OUTPUT", self.root))
        seed_legacy_workspace(self.root)
        self.path = self.root / "studio" / "workspace.json"
        self.ids = count()
        self.jobs = dashboard.Jobs()
        self.enterContext(patch.object(dashboard, "contact_image", return_value="photo"))
        self.enterContext(patch.object(dashboard, "soundtrack", return_value="audio"))
        self.view()  # Complete the legacy migration before comparing the files.

    def command(self, action, project_id=TRAVEL, **fields):
        return dashboard.command(
            {"id": str(next(self.ids)), "action": action, "project_id": project_id, **fields},
            self.jobs,
        )

    def view(self, active="", project_id=TRAVEL, **options):
        return dashboard.payload(active, self.jobs, project_id=project_id, **options)

    def test_dashboard_schedules_cancels_and_catches_up_on_next_start(self):
        with patch("threading.Timer") as timer:
            self.jobs = dashboard.studio_jobs()
            timer.assert_not_called()
            self.command("trash_post", post="japan")
            delay, callback = timer.call_args.args
            self.assertTrue(604790 < delay <= 604800)
            self.assertEqual(callback, self.jobs.cleanup.run)
            timer.return_value.start.assert_called_once()
            self.command("restore_post", post="japan")
            timer.return_value.cancel.assert_called_once()
            self.command("trash_post", post="japan")
            data = load(self.path)
            data["posts"]["japan"]["deleted_at"] = (
                datetime.now(UTC) - timedelta(days=8)
            ).isoformat()
            save(self.path, data)
            self.jobs = dashboard.studio_jobs()
            self.assertFalse((self.root / "japan").exists())
            self.assertNotIn("japan", load(self.path)["posts"])
            self.assertEqual(self.view()["workspace"]["trash"], [])
            self.assertEqual(self.view()["plans"][0]["name"], PLAN)

    def test_completed_post_disappears_even_on_rediscovery_and_restores_exactly(self):
        self.command("final", project="japan", version="original")
        before = self.view("japan")
        draft = before["draft"] | {"caption": "Bewaarde montage"}
        self.command("save", project="japan", draft=draft, revision=before["revision"])
        self.command(
            "metadata",
            post="japan",
            folder="first",
            title="Japan",
            status="geplaatst",
            when="2027-01-02T18:00",
        )
        original = self.view("japan")
        targets = trash.media_ids(self.root, "japan")
        files = {f: f.read_bytes() for f in self.root.rglob("*") if f.is_file() and f != self.path}
        self.assertEqual(self.command("trash_post", post="japan"), {"post": "japan"})
        self.assertEqual(load(self.path)["posts"]["japan"]["trash_targets"], targets)
        with patch.object(dashboard, "Studio", side_effect=AssertionError("opened deleted post")):
            data = self.view("japan", poll=True, previous=original["tick"])
            self.assertEqual(data["project"], "")
            self.assertEqual(data["projects"], [])
            self.assertNotIn("draft", data)
            self.assertEqual(data["workspace"]["types"], original["workspace"]["types"])
            self.assertEqual([p["id"] for p in data["workspace"]["posts"]], [PLAN])
            self.assertEqual(self.view()["workspace"], data["workspace"])
        self.assertEqual({f: f.read_bytes() for f in files}, files)
        self.assertEqual(self.command("restore_post", post="japan"), {"post": "japan"})
        self.assertNotIn("trash_targets", load(self.path)["posts"]["japan"])
        reopened = self.view("japan")
        self.assertEqual(reopened["workspace"], original["workspace"])
        self.assertEqual(reopened["draft"], draft)
        self.assertEqual(reopened["final"], "original")

    def test_plans_and_dated_ideas_leave_the_planner_without_changing_the_pattern(self):
        day = "2026-12-25"
        self.command("weekday", day=4, folders=["first"])
        self.command("calendar_exception", date=day, note="Kerst", folders=[])
        idea = self.command("idea", folder="first", prompt="Arenden", planned_date=day)["post"]
        before = self.view()["workspace"]
        for key in (idea, PLAN):
            self.command("trash_post", post=key)
        data = self.view()
        self.assertEqual(data["plans"], [])
        workspace = data["workspace"]
        self.assertEqual([p["id"] for p in workspace["posts"]], ["japan"])
        self.assertEqual([p["id"] for p in workspace["trash"]], [PLAN, idea])
        for post in workspace["trash"]:
            self.assertEqual(
                set(post), {"id", "title", "folder", "status", "deleted_at", "expires_at"}
            )
            deleted = datetime.fromisoformat(post["deleted_at"])
            self.assertEqual(deleted.tzinfo, UTC)
            self.assertEqual(
                datetime.fromisoformat(post["expires_at"]), deleted + timedelta(days=7)
            )
        for key in ("groups", "calendar_exceptions"):
            self.assertEqual(workspace[key], before[key])
        self.assertFalse((self.root / idea).exists())
        self.assertTrue((self.root / PLAN / "storyboard.json").is_file())
        for key in (idea, PLAN):
            self.command("restore_post", post=key)
        self.assertEqual(self.view()["workspace"], before)
        self.assertEqual(self.jobs.items(), [])

    def test_expired_posts_cannot_be_restored_even_before_cleanup_runs(self):
        self.command("trash_post", post="japan")
        space = Workspace(self.root, ["japan"], [PLAN])
        post = space.post("japan", TRAVEL, trashed=True)
        post["deleted_at"] = (datetime.now(UTC) - timedelta(days=7)).isoformat()
        space.commit()
        before = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError, "hersteltermijn"):
            space.set_trashed(post, False)
        self.assertEqual(self.path.read_bytes(), before)

    def test_stale_commands_cannot_read_or_change_a_trashed_post(self):
        idea = self.command("idea", folder="first", prompt="Reizen")["post"]
        for key in ("japan", PLAN, idea):
            self.command("trash_post", post=key)
        before = self.path.read_bytes()
        with patch.object(self.jobs, "launch", side_effect=AssertionError("started work")):
            for action, fields in (
                ("trash_post", {"post": "japan"}),
                ("save", {"project": "japan"}),
                ("render", {"project": "japan"}),
                ("video", {"project": "japan", "version": "original"}),
                ("open", {"project": "japan"}),
                ("build", {"plan": PLAN}),
                ("metadata", {"post": PLAN, "folder": "first"}),
                ("idea", {"post": idea, "folder": "first"}),
                ("produce", {"post": idea, "folder": "first"}),
                ("plan", {"post": idea, "folder": "first"}),
                ("blueprint", {"post": "japan", "folder": "first", "name": "Opslaan"}),
            ):
                with self.subTest(action=action), self.assertRaises(ValueError):
                    self.command(action, **fields)
        self.assertEqual(self.path.read_bytes(), before)
        self.command("restore_post", post=idea)
        with self.assertRaises(ValueError):
            self.command("restore_post", post=idea)

    def test_trash_is_scoped_to_the_current_owner_of_the_post_type(self):
        before = load(self.path)
        for key in (None, [], "unknown"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.command("trash_post", post=key)
        with self.assertRaises(ValueError):
            dashboard.command({"action": "trash_post", "post": "japan"}, self.jobs)
        with self.assertRaises(ValueError):
            self.command("trash_post", FAUNA, post="japan")
        self.assertEqual(load(self.path), before)
        self.command("trash_post", post="japan")
        self.assertEqual(self.view(project_id=FAUNA)["workspace"]["trash"], [])
        with self.assertRaises(ValueError):
            self.command("restore_post", FAUNA, post="japan")
        self.command("group_name", folder="first", name="Reizen", destination=FAUNA)
        self.assertEqual(self.view()["workspace"]["trash"], [])
        self.assertEqual(self.view(project_id=FAUNA)["workspace"]["trash"][0]["id"], "japan")
        with self.assertRaises(ValueError):
            self.command("restore_post", post="japan")
        self.command("restore_post", FAUNA, post="japan")
        self.assertEqual(self.view("japan", FAUNA)["project"], "japan")

    def test_running_work_blocks_deletion_and_pending_work_is_cancelled(self):
        started = threading.Event()
        release = threading.Event()

        def wait_for_release(progress):
            started.set()
            release.wait(5)
            return {"private": "job details"}

        other = self.command("idea", folder="first", prompt="Ander idee")["post"]
        job = {"action": "test", "project_id": TRAVEL}
        try:
            self.jobs.launch(job | {"id": "a", "project": "japan"}, work=wait_for_release)
            self.assertTrue(started.wait(3))
            self.jobs.launch(job | {"id": "b", "project": PLAN}, work=wait_for_release)
            with self.assertRaisesRegex(ValueError, "Wacht"):
                self.command("trash_post", post="japan")
            self.command("trash_post", post=PLAN)
            self.assertEqual(self.jobs.get("b"), {})
            self.assertTrue(self.jobs.busy(post="japan"))
            self.command("trash_post", post=other)
        finally:
            release.set()
            deadline = time.monotonic() + 5
            while self.jobs.busy():
                if time.monotonic() > deadline:
                    self.fail("Queue did not drain")
                time.sleep(0.01)
        rows = self.jobs.items()
        self.assertEqual([r["state"] for r in rows], ["succeeded"])
        self.command("trash_post", post="japan")
        view = self.view("japan", job_id="a")
        self.assertEqual(view["queue"], [])
        self.assertEqual(view["job"], {})
        self.command("restore_post", post="japan")
        self.assertEqual(self.jobs.items(), [])

    def test_orphan_cleanup_and_trash_keep_other_posts_across_projects(self):
        with self.jobs._db() as db:
            db.executemany(
                """INSERT INTO jobs(id, project, project_id, action, title, state, message, created)
                   VALUES (?,?,?,'build','Test',?,'',0)""",
                [
                    ("a", "japan", TRAVEL, "failed"),
                    ("b", "japan", FAUNA, "succeeded"),
                    ("c", PLAN, TRAVEL, "succeeded"),
                    ("d", "missing", FAUNA, "failed"),
                ],
            )
        self.assertEqual(self.jobs.prune_posts(["japan", PLAN]), 1)
        self.assertEqual(self.jobs.seen, {"a", "b", "c"})
        with patch.object(Workspace, "commit", side_effect=OSError), self.assertRaises(OSError):
            self.command("trash_post", post="japan")
        self.assertEqual(self.jobs.seen, {"a", "b", "c"})
        self.command("trash_post", post="japan")
        self.assertEqual(self.jobs.seen, {"c"})
