"""Seven-day retention for each project's deleted posts."""

import logging
import shutil
import sqlite3
import threading
import weakref
from datetime import UTC, datetime, timedelta

from instarocket.projects import projects

RETENTION = timedelta(days=7)
_RETRY = timedelta(minutes=1)
_log = logging.getLogger(__name__)


def deadline(deleted_at):
    start = datetime.fromisoformat(deleted_at)
    if start.tzinfo is None:
        raise ValueError("Het tijdstip van verwijderen mist een tijdzone.")
    return start.astimezone(UTC) + RETENTION


def expires_at(deleted_at):
    return deadline(deleted_at).isoformat()


def expired(deleted_at):
    return deadline(deleted_at) <= datetime.now(UTC)


def _purge(owner, jobs, now):
    cutoff = (now - RETENTION).isoformat(timespec="microseconds")
    with owner.connect() as db:
        due = db.execute(
            "SELECT id, deleted_at FROM posts WHERE deleted_at<=?", (cutoff,)
        ).fetchall()
    for key, stamp in due:
        try:
            if deadline(stamp) > now or jobs.busy(post=key, project_id=owner.id):
                continue
            with owner.write() as db:
                # Recheck both the deletion and the queue under the same write lock.
                removed = db.execute(
                    """DELETE FROM posts WHERE id=? AND deleted_at=? AND NOT EXISTS (
                           SELECT 1 FROM jobs WHERE project=? AND state IN ('pending', 'running')
                       )""",
                    (key, stamp, key),
                ).rowcount
                if not removed:
                    continue
                db.execute("DELETE FROM jobs WHERE project=?", (key,))
                # post_path validates the ID and rejects symlinks, junctions and escapes.
                # Any I/O failure keeps the tombstone for a later retry.
                target = owner.post_path(key, trashed=True)
                try:
                    shutil.rmtree(target)
                except FileNotFoundError:
                    if target.exists():
                        raise
        except (OSError, sqlite3.Error, ValueError):
            _log.warning("Kon verwijderde post %r nog niet opruimen", key, exc_info=True)


class TrashCleanup:
    """One timer for the next expiry, independent of browser sessions."""

    def __init__(self, jobs):
        self.jobs = weakref.ref(jobs)
        self.timer = None
        self.next_check = None
        self._running = threading.Lock()

    def check_due(self):
        # A laptop can sleep through a timer's deadline.
        when = self.next_check
        if when and datetime.now(UTC) >= when:
            self.run()

    def schedule(self):
        jobs = self.jobs()
        if jobs is None:
            return
        with jobs.lock:
            if self.timer:
                self.timer.cancel()
                self.timer = None
            self.next_check = None
            now = datetime.now(UTC)
            dates = []
            for owner in projects().values():
                try:
                    with owner.connect() as db:
                        oldest = db.execute(
                            "SELECT MIN(deleted_at) FROM posts WHERE deleted_at IS NOT NULL"
                        ).fetchone()[0]
                    if oldest:
                        when = deadline(oldest)
                        dates.append(when if when > now else now + _RETRY)
                except (OSError, sqlite3.Error, ValueError):
                    dates.append(now + _RETRY)
                    _log.warning("Prullenbak wordt later opnieuw gecontroleerd", exc_info=True)
            if dates:
                self.next_check = min(dates)
                seconds = (self.next_check - datetime.now(UTC)).total_seconds()
                self.timer = threading.Timer(max(0.1, seconds), self.run)
                self.timer.name = "instarocket-trash"
                self.timer.daemon = True
                self.timer.start()

    def run(self):
        jobs = self.jobs()
        if jobs is None or not self._running.acquire(blocking=False):
            return
        try:
            now = datetime.now(UTC)
            for owner in projects().values():
                try:
                    _purge(owner, jobs, now)
                except (OSError, sqlite3.Error, ValueError):
                    _log.warning("Prullenbak wordt later opnieuw gecontroleerd", exc_info=True)
            self.schedule()
        finally:
            self._running.release()
