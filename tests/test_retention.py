"""Use real disposable post directories and a fixed clock for trash cleanup."""

import json
import os
import shutil
import tempfile
import threading
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

from instarocket.studio import trash

# These seven days include a Dutch daylight-saving change.
DELETED = "2028-03-25T18:45:00.123456+01:00"
DEADLINE = datetime(2028, 4, 1, 17, 45, 0, 123456, tzinfo=UTC)


class RetentionTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.output = self.root / "output"
        self.studio = self.output / "studio"
        self.studio.mkdir(parents=True)
        self.data = {"posts": {}, "types": {}}
        self.jobs = Mock(spec_set=["busy", "lock"])
        self.jobs.lock = threading.RLock()
        self.jobs.busy.return_value = False

    def add_post(self, key, *, deleted=True, files=True):
        row = {"id": key, "folder": "travel", "status": "concept", "title": key}
        if files:
            (self.output / key).mkdir()
            (self.output / key / "project.json").write_text('{"music":null}')
            (self.studio / key).mkdir()
            (self.studio / key / "draft.json").write_text("{}")
        if deleted:
            targets = trash.media_ids(self.output, key)
            # The keys and file ids must survive saving and reopening workspace.json.
            row.update(deleted_at=DELETED, trash_targets=json.loads(json.dumps(targets)))
        self.data["posts"][key] = row
        return row

    def purge(self, now=DEADLINE):
        return trash.purge(self.output, self.data, self.jobs, now)

    def test_exact_week_deletes_only_the_two_owned_directories_and_post(self):
        self.add_post("japan")
        active = self.add_post("colombia", deleted=False)
        blueprint = {"source_post": "japan", "scenes": [{"role": "Opening"}]}
        self.data["types"]["birds"] = blueprint.copy()
        shared = self.studio / "speech"
        shared.mkdir()
        (shared / "shared.wav").write_bytes(b"cache")
        (self.studio / "queue.sqlite3").write_bytes(b"history")
        (self.studio / "workspace.json").write_bytes(b"untouched")
        (self.output / "japan" / "reel.mp4").write_bytes(b"original")
        version = self.studio / "japan" / "renders" / "001"
        version.mkdir(parents=True)
        (version / "reel.mp4").write_bytes(b"version")
        self.assertEqual(datetime.fromisoformat(trash.expires_at(DELETED)), DEADLINE)
        self.assertEqual(self.purge(DEADLINE - timedelta(microseconds=1)), set())
        self.assertEqual((version / "reel.mp4").read_bytes(), b"version")
        self.assertEqual((self.output / "japan" / "reel.mp4").read_bytes(), b"original")
        self.assertEqual(self.purge(), {"japan"})
        self.assertFalse((self.output / "japan").exists())
        self.assertFalse((self.studio / "japan").exists())
        self.assertEqual(self.data, {"posts": {"colombia": active}, "types": {"birds": blueprint}})
        self.assertTrue((self.output / "colombia" / "project.json").exists())
        self.assertTrue((self.studio / "colombia" / "draft.json").exists())
        self.assertEqual((shared / "shared.wav").read_bytes(), b"cache")
        self.assertEqual((self.studio / "queue.sqlite3").read_bytes(), b"history")
        self.assertEqual((self.studio / "workspace.json").read_bytes(), b"untouched")
        self.assertEqual(self.purge(), set())

    def test_busy_post_is_retried_and_empty_idea_expires_independently(self):
        self.add_post("japan")
        self.add_post("idea", files=False)
        self.jobs.busy.side_effect = lambda post: post == "japan"
        self.assertEqual(self.purge(), {"idea"})
        self.assertIn("japan", self.data["posts"])
        self.assertTrue((self.output / "japan" / "project.json").exists())
        self.assertTrue((self.studio / "japan" / "draft.json").exists())
        self.jobs.busy.side_effect = None
        self.assertEqual(self.purge(DEADLINE + timedelta(hours=8)), {"japan"})
        self.assertEqual(self.data["posts"], {})

    def test_same_name_does_not_authorise_deleting_a_replacement_directory(self):
        self.add_post("japan")
        folder = self.output / "japan"
        # Keep the original in the temporary sandbox so its file id cannot be recycled.
        folder.rename(self.root / "moved")
        folder.mkdir()
        replacement = folder / "project.json"
        replacement.write_bytes(b"new production")
        with self.assertLogs(trash.__name__, "WARNING"):
            self.assertEqual(self.purge(), set())
        self.assertEqual(replacement.read_bytes(), b"new production")
        self.assertIn("japan", self.data["posts"])

    def test_ownership_never_includes_paths_or_shared_studio_data(self):
        keys = (
            "",
            ".",
            "..",
            "../other",
            "x/y",
            "x\\y",
            str(self.root / "other"),
            "Studio",
            "speech",
            "studio.",
            "speech ",
            "queue.sqlite3",
        )
        (self.studio / "queue.sqlite3").write_bytes(b"untouched")
        for key in keys:
            with self.subTest(key=key), self.assertRaises(ValueError):
                trash.media_ids(self.output, key)

    def test_post_directory_link_to_another_post_is_never_followed(self):
        self.add_post("japan")
        self.add_post("colombia", deleted=False)
        link = self.studio / "japan"
        link.rename(self.root / "moved")
        other = self.studio / "colombia"
        if os.name == "nt":
            # A native junction does not require the Windows symlink privilege.
            import _winapi

            _winapi.CreateJunction(str(other), str(link))
        else:
            link.symlink_to(other, target_is_directory=True)
        with self.assertRaises(ValueError):
            trash.media_ids(self.output, "japan")
        with self.assertLogs(trash.__name__, "WARNING"):
            self.assertEqual(self.purge(), set())
        self.assertEqual((other / "draft.json").read_text(), "{}")
        self.assertIn("japan", self.data["posts"])

    def test_locked_files_keep_a_retryable_tombstone(self):
        self.add_post("japan")
        remove = shutil.rmtree
        blocked = self.studio / "japan"

        def partial_cleanup(path):
            if path == blocked:
                raise PermissionError("file in use")
            return remove(path)

        with self.assertLogs(trash.__name__, "WARNING"), patch("shutil.rmtree", partial_cleanup):
            self.assertEqual(self.purge(), set())
        self.assertIn("japan", self.data["posts"])
        self.assertTrue((blocked / "draft.json").exists())
        self.assertEqual(self.purge(), {"japan"})
        self.assertFalse((self.output / "japan").exists())
        self.assertFalse((self.studio / "japan").exists())

    def test_idle_sweep_reloads_disk_and_only_schedules_next_expiry(self):
        self.add_post("japan")
        newer = self.add_post("newer", files=False)
        newer["deleted_at"] = (DEADLINE - timedelta(days=6)).isoformat()
        path = self.studio / "workspace.json"
        path.write_text(json.dumps(self.data))
        cleanup = trash.TrashCleanup(path, self.jobs)
        with (
            patch.object(trash, "datetime", wraps=datetime) as clock,
            patch("threading.Timer") as timer,
        ):
            clock.now.return_value = DEADLINE
            cleanup.run()
            self.assertEqual(json.loads(path.read_text())["posts"], {"newer": newer})
            timer.assert_called_once_with(86400, cleanup.run)
            timer.return_value.start.assert_called_once()
            # A restore in another session must win even if the wake-up is already running.
            newer.pop("deleted_at")
            newer.pop("trash_targets")
            path.write_text(json.dumps({"posts": {"newer": newer}, "types": {}}))
            clock.now.return_value = DEADLINE + timedelta(days=1)
            cleanup.run()
            self.assertEqual(json.loads(path.read_text())["posts"], {"newer": newer})
            timer.assert_called_once()

    def test_idle_cleanup_retries_on_transient_file_errors_then_stops(self):
        self.add_post("japan")
        path = self.studio / "workspace.json"
        path.write_text(json.dumps(self.data))
        cleanup = trash.TrashCleanup(path, self.jobs)
        with (
            patch.object(trash, "datetime", wraps=datetime) as clock,
            patch("threading.Timer") as timer,
        ):
            clock.now.return_value = DEADLINE
            with (
                self.assertLogs(trash.__name__, "WARNING"),
                patch.object(trash, "load", side_effect=PermissionError("workspace in use")),
            ):
                cleanup.run()
            self.assertEqual(json.loads(path.read_text()), self.data)
            timer.assert_called_once_with(60, cleanup.run)
            timer.return_value.start.assert_called_once()
            clock.now.return_value += timedelta(seconds=60)
            timer.call_args.args[1]()
            self.assertEqual(json.loads(path.read_text())["posts"], {})
            timer.assert_called_once()
