"""Discover portable project folders. Each contains one independent SQLite catalogue."""

import os
import re
import sqlite3
import threading
import uuid
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from .storage import ROOT, load, save

DIRECTORY = ROOT / "projects"
POST_ID = re.compile(r"reel-\d{8}-\d{6}-\d{6}")
_LOCK = threading.RLock()
_registry = {}
_last_scan = None


def production_assets(post_root):
    """Files explicitly placed in this project's media and branding folders."""
    project_root = post_root.parent.parent
    if post_root.parent.name != "posts" or project_root.parent != DIRECTORY:
        return
    for folder in ("assets", "branding"):
        base = project_root / folder
        if base.resolve() != base:
            continue
        for path in base.rglob("*"):
            if path.is_file() and path.resolve() == path:
                yield path.relative_to(project_root), path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS project (
    id TEXT PRIMARY KEY, revision INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS post_types (
    id TEXT PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE
);
CREATE TABLE IF NOT EXISTS weekly_schedule (
    post_type_id TEXT NOT NULL REFERENCES post_types(id) ON DELETE CASCADE,
    weekday INTEGER NOT NULL CHECK (weekday BETWEEN 0 AND 6),
    PRIMARY KEY (post_type_id, weekday)
);
CREATE TABLE IF NOT EXISTS blueprints (
    id TEXT PRIMARY KEY, post_type_id TEXT REFERENCES post_types(id) ON DELETE SET NULL,
    name TEXT NOT NULL COLLATE NOCASE, design TEXT NOT NULL,
    UNIQUE (post_type_id, name)
);
CREATE TABLE IF NOT EXISTS calendar (
    day TEXT PRIMARY KEY, entry TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS posts (
    id TEXT PRIMARY KEY, post_type_id TEXT REFERENCES post_types(id) ON DELETE SET NULL,
    title TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'concept',
    scheduled TEXT NOT NULL DEFAULT '', planned_date TEXT NOT NULL DEFAULT '',
    created TEXT NOT NULL, deleted_at TEXT,
    stage TEXT NOT NULL DEFAULT 'idea', prompt TEXT NOT NULL,
    blueprint_id TEXT REFERENCES blueprints(id) ON DELETE SET NULL,
    blueprint_snapshot TEXT, settings TEXT NOT NULL, summary TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS posts_active ON posts(deleted_at, created DESC);
CREATE INDEX IF NOT EXISTS posts_by_type ON posts(post_type_id, status, created DESC);
CREATE INDEX IF NOT EXISTS posts_by_blueprint ON posts(blueprint_id) WHERE blueprint_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS posts_by_date ON posts(planned_date, scheduled);
"""


@dataclass(frozen=True)
class Project:
    id: str
    root: Path

    @property
    def name(self):
        return self.root.name

    @property
    def database(self):
        return self.root / "project.sqlite3"

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.database, timeout=10, isolation_level=None)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            yield db

    @contextmanager
    def write(self):
        with self.connect() as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.execute("UPDATE project SET revision=revision+1")

    def initialize(self):
        from .studio.queueing import ensure_jobs

        for name in ("posts", "trash", "branding", "blueprints", "assets/images",
                     "assets/videos", "assets/audio", "assets/fonts"):
            directory = self.root / name
            if directory.resolve() != self.root / name:
                raise ValueError(f"Ongeldige projectmap: {directory}")
            directory.mkdir(parents=True, exist_ok=True)
        if self.database.is_symlink():
            raise ValueError("Een projectdatabase moet in de projectmap staan.")
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(_SCHEMA)
            db.execute("INSERT INTO project(id) SELECT ? WHERE NOT EXISTS(SELECT 1 FROM project)", (self.id,))
            if db.execute("SELECT id FROM project").fetchone()[0] != self.id:
                raise ValueError(f"De database hoort niet bij project {self.name}.")
            ensure_jobs(db)

    def post_path(self, key, *, trashed=False):
        if not isinstance(key, str) or not POST_ID.fullmatch(key):
            raise ValueError("Ongeldige post-id.")
        path = self.root / ("trash" if trashed else "posts") / key
        if path.resolve() != path or path.is_symlink() or path.is_junction():
            raise ValueError("Onveilige postmap.")
        return path


def initialize_folder(root, key=None):
    """Create an empty catalogue. The manifest is written last for discovery."""
    if root.parent != DIRECTORY or root.resolve() != root or root.is_junction():
        raise ValueError("Ongeldige projectmap.")
    root.mkdir(exist_ok=True)
    if (root / "project.json").exists() or (root / "project.sqlite3").exists():
        raise ValueError("Deze projectmap is al in gebruik.")
    item = Project(key or uuid.uuid4().hex, root)
    item.initialize()
    save(root / "project.json", {"id": item.id, "created": datetime.now(UTC).isoformat()})
    return item


def projects(*, refresh=False):
    """Only inspect project manifests at startup or after a folder change."""
    global _registry, _last_scan
    with _LOCK:
        DIRECTORY.mkdir(exist_ok=True)
        changed = DIRECTORY.stat().st_mtime_ns
        if not refresh and _registry and _last_scan == changed:
            return dict(_registry)
        found = []
        for root in DIRECTORY.iterdir():
            if root.name.startswith(".") or not root.is_dir() or root.resolve() != root:
                continue
            manifest = root / "project.json"
            if not manifest.is_file() or manifest.is_symlink():
                continue
            info = load(manifest)
            key = uuid.UUID(info["id"]).hex
            item = Project(key, root)
            if item != _registry.get(key) or not item.database.exists() or refresh:
                item.initialize()
            found.append((info["created"], item))
        if not found:
            found.append(("", initialize_folder(DIRECTORY / "Mijn project")))
        registry = {p.id: p for _, p in sorted(found, key=lambda pair: pair[0])}
        if len(found) != len(registry):
            raise ValueError("Twee projectmappen hebben dezelfde id. Bewaar reservekopieën buiten projects/.")
        _registry = registry
        _last_scan = DIRECTORY.stat().st_mtime_ns
        return dict(_registry)


def project(project_id):
    try:
        return projects()[project_id]
    except (KeyError, TypeError) as exc:
        raise ValueError("Kies een bestaand project.") from exc


def name_project(name, key=None):
    if name.startswith(".") or name.endswith(".") or any(c in name for c in '<>:"/\\|?*') or (
        os.name == "nt" and os.path.isreserved(name)
    ):
        raise ValueError("Kies een geldige mapnaam voor dit project.")
    with _LOCK:
        target = DIRECTORY / name
        old = project(key) if key else None
        if old and old.name == name:
            return old.id
        if target.exists() and not (old and old.root.samefile(target)):
            raise ValueError("Deze projectmap bestaat al.")
        if old:
            old.root.rename(target)
        else:
            key = initialize_folder(target).id
        projects(refresh=True)
        return key
