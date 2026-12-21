"""Exercise the local production queue without starting a model, provider or encoder."""

import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from instarocket.storage import save
from instarocket.studio import dashboard, editor

TRAVEL = "falcotravel"
FAUNA = "faunamap"


class DashboardQueueTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for module in (dashboard, editor):
            self.enterContext(patch.object(module, "OUTPUT", self.root))
        for target in (
            "generation.codex.check_login",
            "generation.codex.ask",
            "generation.codex.image",
            "generation.media.find",
            "voice.synthesis.install",
        ):
            self.enterContext(patch(f"instarocket.{target}", side_effect=AssertionError(target)))

        self.jobs = dashboard.Jobs()
        self.started = threading.Event()
        self.release = threading.Event()
        self.steps = []
        self.fail_plan = set()
        self.fail_build = set()
        self.prompts = {}
        self.enterContext(patch.object(dashboard, "plan_task", side_effect=self.plan))
        self.builder = self.enterContext(
            patch.object(dashboard, "build_task", side_effect=self.build)
        )
        self.folders = {}
        for project_id, name in ((TRAVEL, "Reizen"), (FAUNA, "Dieren")):
            result = dashboard.command(
                {
                    "action": "group_name",
                    "id": "group-" + project_id,
                    "project_id": project_id,
                    "project": "",
                    "folder": "",
                    "name": name,
                    "days": [],
                    "default_type": "",
                },
                self.jobs,
            )
            self.folders[project_id] = result["folder"]
        # Always unblock and finish workers before restoring the production functions.
        self.addCleanup(self.drain)

    def plan(self, key, project, progress):
        prompt = project["prompt"]
        self.prompts[key] = prompt
        self.steps.append(("plan", prompt))
        progress("Storyboard")
        if not self.started.is_set():
            self.started.set()
            if not self.release.wait(10):
                raise TimeoutError("Test did not release first production")
        if prompt in self.fail_plan:
            raise ValueError("Storyboard mislukt")
        folder = self.root / key
        folder.mkdir(exist_ok=True)
        save(folder / "project.json", project)
        shots = [
            {"id": 1, "source": "ai", "image_prompt": "Ochtendlicht"},
            {"id": 2, "source": "web", "query": "Rivier"},
        ]
        save(folder / "storyboard.json", {"title": prompt, "scenes": shots})
        return {"plan": key, "tokens": 0}

    def build(self, cmd, progress):
        key = cmd["plan"]
        prompt = self.prompts[key]
        self.steps.append(("build", prompt))
        progress("Montage")
        if prompt in self.fail_build:
            raise ValueError("Montage mislukt")
        return {"project": key}

    def produce(self, key, prompt, project_id=TRAVEL, **kwargs):
        return dashboard.command(
            {
                "id": key,
                "action": "produce",
                "project_id": project_id,
                "project": "",
                "folder": self.folders[project_id],
                "title": prompt,
                "prompt": prompt,
                "duration": 12,
                "mode": "hybrid",
                **kwargs,
            },
            self.jobs,
        )

    def view(self, project_id=TRAVEL, **options):
        return dashboard.payload("", self.jobs, project_id=project_id, **options)

    def drain(self):
        self.release.set()
        deadline = time.monotonic() + 5
        while True:
            rows = self.view(global_queue=True)["queue"]
            if all(row["state"] in {"succeeded", "failed"} for row in rows):
                return rows
            if time.monotonic() >= deadline:
                self.fail(f"Queue did not finish: {rows!r}")
            time.sleep(0.01)

    def test_fifo_across_projects_with_scoped_and_global_overviews(self):
        self.produce("a", "Japan", extra=0)
        self.assertTrue(self.started.wait(5))
        self.produce("b", "Peru")
        result = dashboard.command(
            {
                "id": "switch",
                "action": "switch_project",
                "project_id": TRAVEL,
                "target_project": FAUNA,
                "project": "",
            },
            self.jobs,
        )
        self.assertEqual(result["project_id"], FAUNA)
        self.produce("c", "Kraanvogels", FAUNA)
        travel = self.view()
        self.assertEqual([r["id"] for r in travel["queue"]], ["b", "a"])
        self.assertEqual([r["id"] for r in self.view(FAUNA)["queue"]], ["c"])
        combined = self.view(FAUNA, global_queue=True)
        self.assertEqual(combined["workspace"]["project_id"], FAUNA)
        self.assertEqual([p["title"] for p in combined["workspace"]["posts"]], ["Kraanvogels"])
        rows = combined["queue"]
        self.assertEqual(
            [(r["id"], r["project_id"], r["state"]) for r in rows],
            [("c", FAUNA, "pending"), ("b", TRAVEL, "pending"), ("a", TRAVEL, "running")],
        )
        posts = travel["workspace"]["posts"] + combined["workspace"]["posts"]
        self.assertEqual(len(posts), 3)
        self.assertEqual({row["action"] for row in rows}, {"produce"})
        self.assertEqual(
            {r["project"]: r["title"] for r in rows}, {p["id"]: p["title"] for p in posts}
        )
        self.assertEqual(self.steps, [("plan", "Japan")])

        finished = self.drain()
        self.assertEqual([row["state"] for row in finished], ["succeeded"] * 3)
        self.assertEqual(
            self.steps,
            [(step, p) for p in ("Japan", "Peru", "Kraanvogels") for step in ("plan", "build")],
        )
        self.assertEqual([call.args[0]["extra"] for call in self.builder.call_args_list], [0, 2, 2])
        self.assertEqual(
            self.builder.call_args_list[0].args[0]["descriptions"], ["Ochtendlicht", "Rivier"]
        )

    def test_global_queue_only_shares_metadata_across_projects(self):
        self.produce("private", "Japan")
        self.assertTrue(self.started.wait(5))
        post = self.drain()[0]["project"]
        other = dashboard.payload(
            post, self.jobs, project_id=FAUNA, global_queue=True, job_id="private"
        )
        self.assertEqual([row["id"] for row in other["queue"]], ["private"])
        self.assertTrue({"command", "result", "settings"}.isdisjoint(other["queue"][0]))
        self.assertEqual(other["job"], {})
        self.assertEqual(other["plans"], [])
        self.assertEqual(other["workspace"]["posts"], [])

    def test_invalid_fallback_budget_is_rejected_before_creating_a_post(self):
        for index, value in enumerate((-1, 17, True, 2.5)):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.produce(str(index), "Japan", extra=value)
        view = self.view()
        self.assertEqual(view["queue"], [])
        self.assertEqual(view["workspace"]["posts"], [])
        self.assertFalse(self.started.is_set())

    def test_repeated_delivery_does_not_create_new_posts_or_repeat_production(self):
        self.produce("same", "Japan")
        self.assertTrue(self.started.wait(5))
        self.produce("same", "Japan")
        self.produce("next", "Peru")
        self.produce("next", "Peru")
        self.assertEqual([row["id"] for row in self.drain()], ["next", "same"])
        self.produce("same", "Japan")
        self.assertEqual(len(self.drain()), 2)
        self.assertEqual(len(self.view()["workspace"]["posts"]), 2)
        self.assertEqual(
            self.steps, [("plan", "Japan"), ("build", "Japan"), ("plan", "Peru"), ("build", "Peru")]
        )

    def test_plan_and_build_failures_leave_the_next_job_runnable(self):
        self.fail_plan.add("Japan")
        self.fail_build.add("Peru")
        self.produce("first", "Japan")
        self.assertTrue(self.started.wait(5))
        self.produce("second", "Peru")
        self.produce("third", "Chili")
        rows = self.drain()
        self.assertEqual(
            [(row["id"], row["state"]) for row in rows],
            [("third", "succeeded"), ("second", "failed"), ("first", "failed")],
        )
        self.assertIn("Storyboard mislukt", rows[2]["error"])
        self.assertIn("Montage mislukt", rows[1]["error"])
        self.assertEqual(
            self.steps,
            [
                ("plan", "Japan"),
                ("plan", "Peru"),
                ("build", "Peru"),
                ("plan", "Chili"),
                ("build", "Chili"),
            ],
        )


if __name__ == "__main__":
    unittest.main()
