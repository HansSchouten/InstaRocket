"""Seven-day retention for posts removed in Studio."""

import logging
import os
import shutil
import threading
import weakref
from datetime import UTC, datetime, timedelta
from pathlib import Path

from instarocket.storage import load, save

RETENTION = timedelta(days=7)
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


def _paths(output, key):
    # CLI productions can be named e.g. "japan". Never interpret a post id as a path.
    if (
        not isinstance(key, str)
        or key.strip(" .") != key
        or not key
        or key.casefold() in {"studio", "speech"}
        or any(c in key for c in "/\\:\0")
        or Path(key).name != key
        or getattr(os.path, "isreserved", lambda _: False)(key)
    ):
        raise ValueError("Ongeldige map voor deze post.")
    studio = output / "studio"
    for base in (output, studio):
        target = base / key
        if (
            base.is_symlink()
            or base.is_junction()
            or target.is_symlink()
            or target.is_junction()
            or target.resolve().parent != base.resolve()
            or (target.exists() and not target.is_dir())
        ):
            raise ValueError("De map van deze post kan niet veilig worden verwijderd.")
    return {"production": output / key, "studio": studio / key}


def media_ids(output, key):
    """Remember the directories we own now. Never purge replacements created later."""
    identifiers = {}
    for kind, path in _paths(output, key).items():
        if path.is_dir():
            info = path.stat()
            identifiers[kind] = [info.st_dev, info.st_ino, getattr(info, "st_birthtime_ns", None)]
    return identifiers


def purge(output, data, jobs, now):
    """The caller holds the queue lock and saves the catalogue after removing media."""
    removed = set()
    posts = data["posts"]
    for key, post in list(posts.items()):
        if not post.get("deleted_at"):
            continue
        try:
            if deadline(post["deleted_at"]) > now or jobs.busy(post=key):
                continue
            if post["id"] != key or any(k != key and k.casefold() == key.casefold() for k in posts):
                raise ValueError("Dubbelzinnige postmap.")
            targets = _paths(output, key)
            present = media_ids(output, key)
            if any(post.get("trash_targets", {}).get(k) != v for k, v in present.items()):
                raise ValueError("Een map is na het verwijderen vervangen.")
            for kind in present:
                shutil.rmtree(targets[kind])
            # Keep the tombstone until both directories are gone, even after a partial failure.
            del posts[key]
            removed.add(key)
        except (OSError, ValueError, KeyError, TypeError):
            _log.warning("Kon verwijderde post %r nog niet opruimen", key, exc_info=True)
    return removed


class TrashCleanup:
    """One wake-up for the next expiry, independent of browser sessions and reruns."""

    def __init__(self, path, jobs):
        self.path = path
        self.jobs = weakref.ref(jobs)
        self.timer = None
        self.next_check = None

    def check_due(self):
        # A laptop may sleep through the deadline while its timer is suspended.
        if self.next_check and datetime.now(UTC) >= self.next_check:
            self.run()

    def schedule(self, posts):
        # Called under the same lock as trash / restore. An empty bin needs no worker.
        if self.timer:
            self.timer.cancel()
            self.timer = None
        self.next_check = None
        dates = [deadline(p["deleted_at"]) for p in posts.values() if p.get("deleted_at")]
        if dates:
            now = datetime.now(UTC)
            self._wake_at(min(d if d > now else now + timedelta(minutes=1) for d in dates))

    def _wake_at(self, when):
        self.next_check = when
        seconds = max((when - datetime.now(UTC)).total_seconds(), 0)
        self.timer = threading.Timer(seconds, self.run)
        self.timer.name = "instarocket-trash"
        self.timer.daemon = True
        self.timer.start()

    def run(self):
        jobs = self.jobs()
        if jobs is None:
            return
        with jobs.lock:
            try:
                data = load(self.path)
                if purge(self.path.parent.parent, data, jobs, datetime.now(UTC)):
                    save(self.path, data)
                self.schedule(data["posts"])
            except (OSError, ValueError):
                _log.warning("Prullenbak wordt later opnieuw gecontroleerd", exc_info=True)
                self._wake_at(datetime.now(UTC) + timedelta(minutes=1))
