"""Exercise the local scheduler using synthetic jobs and temporary directories."""

import subprocess
import sys
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from textwrap import dedent

from instarocket.studio.queueing import Jobs


def job(key, group="travel"):
    return {
        "id": key,
        "action": "example",
        "project_id": group,
        "project": "post-" + key,
        "title": f"Post {key}",
        "settings": {"prompt": "Voorbeeld"},
    }


class QueueTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)

    def wait_idle(self, jobs):
        deadline = time.monotonic() + 8
        while jobs.busy():
            if time.monotonic() > deadline:
                self.fail(f"Queue did not finish: {jobs.items()}")
            time.sleep(0.01)

    def child_process(self, code):
        subprocess.run(
            [sys.executable, "-c", dedent(code), str(self.path)],
            cwd=Path(__file__).resolve().parents[1],
            timeout=10,
            check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

    def test_fifo_status_filters_snapshots_and_failure_isolation(self):
        started = threading.Event()
        resume = threading.Event()
        calls = []

        def run(cmd, progress):
            calls.append(cmd["id"])
            if cmd["id"] == "one":
                progress("In behandeling")
                started.set()
                resume.wait(8)
            if cmd["id"] == "two":
                raise ValueError("Voorbeeldfout")
            return {"word": cmd["settings"]["prompt"]}

        jobs = Jobs(runner=run)
        self.assertEqual(jobs.status, {})
        self.assertEqual(jobs.get("unknown"), {})
        try:
            jobs.launch(job("one"))
            self.assertTrue(started.wait(5))
            jobs.launch(job("two", "birds"))
            next_job = job("three")
            jobs.launch(next_job)
            next_job["settings"]["prompt"] = "Gewijzigd"
            for key in ["one", "two", "three"]:
                jobs.launch(job(key))
            self.assertEqual(jobs.status["id"], "one")
            self.assertEqual(jobs.get("one")["message"], "In behandeling")
            self.assertEqual(jobs.get("one")["state"], "running")
            self.assertEqual(jobs.get("two")["state"], "pending")
            self.assertTrue(jobs.get("two")["running"])
            self.assertIsNone(jobs.get("two")["started"])
            self.assertTrue(jobs.busy(project_id="birds"))
            self.assertTrue(jobs.busy(post="post-two"))
            self.assertFalse(jobs.busy(post="post-two", project_id="travel"))
            self.assertEqual([j["id"] for j in jobs.items("travel")], ["three", "one"])
            self.assertEqual(calls, ["one"])
        finally:
            resume.set()
            self.wait_idle(jobs)
        self.assertEqual(calls, ["one", "two", "three"])
        self.assertEqual(jobs.get("two")["error"], "Voorbeeldfout")
        self.assertEqual(jobs.get("three")["result"], {"word": "Voorbeeld"})
        self.assertFalse(jobs.status["running"])
        self.assertEqual([j["state"] for j in jobs.items()], ["succeeded", "failed", "succeeded"])
        for item in jobs.items():
            self.assertEqual(
                set(item),
                {
                    "id",
                    "action",
                    "project_id",
                    "project",
                    "title",
                    "state",
                    "message",
                    "error",
                    "created",
                    "started",
                    "finished",
                },
            )
            self.assertLessEqual(item["created"], item["started"])
            self.assertLessEqual(item["started"], item["finished"])
        self.assertLessEqual(jobs.get("one")["finished"], jobs.get("two")["started"])

    def test_shared_queue_with_concurrent_submissions_and_persistent_history(self):
        calls = []
        running = threading.Lock()
        overlaps = []

        def run(cmd, progress):
            if not running.acquire(blocking=False):
                overlaps.append(cmd["id"])
                return {}
            try:
                calls.append(cmd["id"])
                time.sleep(0.01)
                return {"completed": cmd["id"]}
            finally:
                running.release()

        first, second = Jobs(self.path, run), Jobs(self.path, run)
        self.assertIs(first.lock, second.lock)
        with ThreadPoolExecutor(max_workers=4) as pool:
            tasks = [
                pool.submit(handle.launch, job(str(i)))
                for i in range(10)
                for handle in (first, second)
            ]
            for task in tasks:
                task.result(timeout=5)
        self.wait_idle(first)
        self.assertFalse(overlaps)
        self.assertEqual(len(calls), 10)
        self.assertEqual(calls, [r["id"] for r in reversed(second.items())])
        reopened = Jobs(self.path, run)
        reopened.launch(job("5"))
        self.assertEqual(reopened.seen, set(calls))
        self.assertFalse(reopened.busy())
        self.assertEqual(len(calls), 10)
        self.assertEqual(reopened.get("5")["result"], {"completed": "5"})
        self.assertEqual(reopened.items(), first.items())

    def test_shared_worker_uses_submitting_handler_and_recovers_from_bad_result(self):
        first = Jobs(self.path, lambda cmd, progress: {"owner": "first"})
        second = Jobs(self.path, lambda cmd, progress: {"owner": "second"})
        with first.lock:
            first.launch(job("a"))
            second.launch(job("b"), lambda progress: object())
            second.launch(job("c"))
        self.wait_idle(first)
        self.assertEqual(second.get("a")["result"], {"owner": "first"})
        self.assertEqual(first.get("b")["state"], "failed")
        self.assertEqual(first.get("c")["result"], {"owner": "second"})

    def test_second_process_does_not_override_active_worker(self):
        started = threading.Event()
        release = threading.Event()

        def run(cmd, progress):
            started.set()
            release.wait(12)
            return {"owner": "original"}

        jobs = Jobs(self.path, run)
        try:
            jobs.launch(job("first"))
            self.assertTrue(started.wait(5))
            self.child_process("""
                import sys, threading
                from instarocket.studio.queueing import Jobs
                unexpected = threading.Event()
                jobs = Jobs(sys.argv[1], lambda cmd, progress: unexpected.set())
                jobs.launch({"id":"second","project_id":"birds","project":"post","action":"example"})
                assert not unexpected.wait(0.25)
                assert jobs.get("first")["state"] == "running"
                assert jobs.get("second")["state"] == "pending"
            """)
        finally:
            release.set()
            self.wait_idle(jobs)
        self.assertEqual(jobs.get("second")["result"], {"owner": "original"})

    def test_restart_skips_interrupted_call_and_resumes_pending_once(self):
        # A test process exits during the first synthetic call, before its result
        # can be committed. A fresh worker must never silently repeat that call.
        self.child_process("""
            import os, sys, threading
            from instarocket.studio.queueing import Jobs
            def interrupted(cmd, progress):
                progress("Halfway")
                os._exit(0 if cmd["id"] == "before" else 1)
            jobs = Jobs(sys.argv[1], interrupted)
            with jobs.lock:
                for key in ("before","next","last"):
                    jobs.launch({"id":key,"action":"example","project":"one","data":key})
            threading.Event().wait(5)
            sys.exit(2)
        """)
        calls = []

        def resume(cmd, progress):
            calls.append(cmd["data"])
            return {"ok": True}

        jobs = Jobs(self.path, resume)
        self.wait_idle(jobs)
        self.assertEqual(calls, ["next", "last"])
        self.assertEqual(jobs.get("before")["state"], "failed")
        self.assertIn("gestopt", jobs.get("before")["error"])
        self.assertTrue(jobs.get("last")["result"]["ok"])
        jobs.launch(job("before"))
        self.assertFalse(jobs.busy())
        self.assertEqual(calls, ["next", "last"])
