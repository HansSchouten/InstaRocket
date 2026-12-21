"""Calendar changes only affect the active project's local schedule."""

import tempfile
import unittest
from itertools import count
from pathlib import Path
from unittest.mock import patch

from instarocket.storage import load, save
from instarocket.studio import dashboard, editor
from instarocket.studio.workspace import Workspace

FAUNA = "faunamap"
TRAVEL = "falcotravel"
DAY = "2028-02-29"


class PlannerTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for module in (dashboard, editor):
            self.enterContext(patch.object(module, "OUTPUT", self.root))
        self.jobs = dashboard.Jobs()
        self.launch = self.enterContext(patch.object(self.jobs, "launch"))
        self.ids = count()
        self.birds = self.command("group_name", name="Vogels", days=[1])["folder"]
        self.photo = self.command("group_name", name="Weekfoto")["folder"]
        self.travel = self.command("group_name", TRAVEL, name="Reizen")["folder"]
        self.idea = {"folder": self.birds, "prompt": "Kraanvogels in Japan"}
        self.path = self.root / "studio" / "workspace.json"

    def command(self, action, project_id=FAUNA, **fields):
        return dashboard.command(
            {"id": str(next(self.ids)), "action": action, "project_id": project_id, **fields},
            self.jobs,
        )

    def overview(self, project_id=FAUNA):
        return Workspace(self.root, [], []).overview(project_id)

    def test_calendar_exceptions_are_scoped_and_do_not_change_posts_or_rhythm(self):
        self.command("idea", **self.idea, planned_date=DAY)
        before = self.overview()
        self.command(
            "calendar_exception",
            date=DAY,
            folders=[self.photo, self.birds, self.photo],
            note="  Extra post  ",
        )
        self.command("calendar_exception", TRAVEL, date=DAY, folders=[])
        self.assertEqual(
            self.overview()["calendar_exceptions"],
            {DAY: {"folders": [self.photo, self.birds], "note": "Extra post"}},
        )
        self.command("calendar_exception", date=DAY, folders=[])
        self.assertEqual(self.overview()["calendar_exceptions"][DAY]["folders"], [])
        self.command("calendar_exception", date=DAY, reset=True)
        self.assertEqual(self.overview(), before)
        self.assertEqual(
            self.overview(TRAVEL)["calendar_exceptions"], {DAY: {"folders": [], "note": ""}}
        )
        self.launch.assert_not_called()

    def test_bad_exception_requests_do_not_overwrite_an_existing_day(self):
        valid = {"date": DAY, "folders": [self.birds], "note": "a" * 280}
        self.command("calendar_exception", **valid)
        saved = self.path.read_bytes()
        for changes in (
            {"date": "2027-02-29"},
            {"date": "20280229"},
            {"date": "2028-W09-2"},
            {"date": "2028-02-29T14:00"},
            {"date": None},
            {"date": ""},
            {"note": "a" * 281},
            {"note": 7},
            {"folders": [self.birds, self.travel]},
            {"folders": ["missing"]},
            {"folders": [None]},
            {"folders": self.birds},
            {"reset": "false"},
            {"project_id": "missing"},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.command("calendar_exception", **(valid | changes))
        with self.assertRaises(ValueError):
            self.command("calendar_exception", date=DAY)
        self.assertEqual(self.path.read_bytes(), saved)
        self.launch.assert_not_called()

    def test_moving_a_type_cleans_only_its_source_project_exceptions(self):
        self.command("calendar_exception", date=DAY, folders=[self.photo, self.birds], note="Week")
        self.command("calendar_exception", TRAVEL, date=DAY, folders=[self.travel])
        post = self.command("idea", **self.idea, planned_date=DAY)["post"]
        self.command("group_name", name="Vogels", folder=self.birds, destination=TRAVEL)
        self.assertEqual(
            self.overview()["calendar_exceptions"][DAY], {"folders": [self.photo], "note": "Week"}
        )
        travel = self.overview(TRAVEL)
        self.assertEqual(travel["calendar_exceptions"][DAY]["folders"], [self.travel])
        self.assertEqual(travel["posts"][0]["id"], post)
        self.assertEqual(travel["posts"][0]["planned_date"], DAY)
        self.launch.assert_not_called()

    def test_reading_a_pre_calendar_workspace_never_migrates_or_rewrites_it(self):
        post = self.command("idea", **self.idea)["post"]
        data = load(self.path)
        data.pop("calendar_exceptions", None)
        data["posts"][post].pop("planned_date", None)
        save(self.path, data)
        with patch.object(Workspace, "commit", side_effect=AssertionError("unexpected write")):
            view = self.overview()
            self.assertEqual(view["calendar_exceptions"], {})
            self.assertEqual(view["posts"][0]["planned_date"], "")
            self.command("calendar_exception", date=DAY, reset=True)
        self.assertEqual(load(self.path), data)

    def test_idea_date_survives_edits_and_stays_out_of_render_settings(self):
        for action in ("plan", "produce"):
            with self.subTest(action=action):
                post = self.command("idea", **self.idea, planned_date=DAY)["post"]
                self.command("idea", **self.idea, post=post, title="Nieuwe titel")
                self.command(action, **self.idea, post=post)
                self.assertEqual(self.overview()["posts"][0]["planned_date"], DAY)
                settings = self.launch.call_args.args[0]["settings"]
                self.assertNotIn("planned_date", settings)
                self.assertEqual(settings["prompt"], self.idea["prompt"])
        self.assertEqual(self.launch.call_count, 2)

    def test_concept_date_is_editable_independently_of_publication(self):
        post = self.command("idea", **self.idea)["post"]
        meta = {"folder": self.birds, "post": post, "title": "Japan", "status": "concept"}
        self.assertEqual(self.overview()["posts"][0]["planned_date"], "")
        for planned in (DAY, "2028-03-01", ""):
            self.command("metadata", **meta, planned_date=planned)
            self.command("metadata", **meta)
            row = self.overview()["posts"][0]
            self.assertEqual(
                (row["planned_date"], row["status"], row["when"]), (planned, "concept", "")
            )
        self.command("idea", **self.idea, post=post, planned_date=DAY)
        for status in ("ingepland", "geplaatst"):
            when = "2028-03-01T10:30"
            self.command("metadata", **(meta | {"status": status, "when": when}))
            row = self.overview()["posts"][0]
            self.assertEqual((row["planned_date"], row["when"]), ("", when))
        self.launch.assert_not_called()

    def test_invalid_planned_dates_never_create_posts_or_jobs(self):
        post = self.command("idea", **self.idea, planned_date=DAY)["post"]
        before = self.path.read_bytes()
        for action in ("idea", "plan", "produce", "metadata"):
            for value in ("2027-02-29", "20280229", "2028-02-29T14:00", " ", None):
                with self.subTest(action=action, value=value), self.assertRaises(ValueError):
                    self.command(
                        action,
                        **self.idea,
                        post=post,
                        title="Wijzig",
                        status="concept",
                        planned_date=value,
                    )
        self.assertEqual(self.path.read_bytes(), before)
        self.launch.assert_not_called()
