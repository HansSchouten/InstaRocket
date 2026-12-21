"""Durable FIFO per project. Only the overview combines data across projects."""

import json
import sqlite3
import threading
import time
from contextlib import closing, contextmanager

from instarocket.projects import project, projects

from . import job_log

_FIELDS = """id, action, project, title, state, message, error, created, started, finished,
             json_extract(command,'$.preview_id') AS preview_id,
             coalesce(json_extract(command,'$.start'), json_extract(result,'$.start')) AS start_frame,
             coalesce(json_extract(command,'$.end'), json_extract(result,'$.end')) AS end_frame,
             CASE WHEN action='revoice' THEN json_extract(command,'$.voice') END AS voice,
             CASE WHEN action='revoice' THEN json_extract(result,'$.version') END AS result_version"""
_ACTIVE = "state IN ('pending', 'running')"


def ensure_jobs(db):
    """Create the queue in this project's database without committing caller changes."""
    db.execute("""
        CREATE TABLE IF NOT EXISTS jobs (
            id TEXT PRIMARY KEY NOT NULL,
            action TEXT NOT NULL, project TEXT, title TEXT NOT NULL,
            state TEXT NOT NULL, message TEXT NOT NULL, error TEXT NOT NULL DEFAULT '',
            created REAL NOT NULL, started REAL, finished REAL,
            command TEXT NOT NULL, result TEXT
        )
    """)
    db.execute("CREATE INDEX IF NOT EXISTS jobs_by_state ON jobs(state)")
    db.execute("CREATE INDEX IF NOT EXISTS jobs_by_post ON jobs(project, state)")
    db.execute("CREATE INDEX IF NOT EXISTS jobs_by_time ON jobs(created DESC, id DESC)")
    db.execute("""
        CREATE TRIGGER IF NOT EXISTS post_renamed AFTER UPDATE OF title ON posts
        WHEN NEW.title <> OLD.title
        BEGIN
            UPDATE jobs SET title=NEW.title WHERE project=NEW.id;
        END
    """)
    job_log.initialize(db)


def _scope(project_id):
    return projects().values() if project_id is None else (project(project_id),)


class _Worker:
    def __init__(self):
        self.lock = threading.Lock()
        self.thread = None


class Jobs:
    def __init__(self, runner):
        # The hub has no queue database. Commands and results stay with their project.
        self.runner = runner
        self.lock = threading.RLock()
        self._workers = {}
        for owner in projects().values():
            with owner.connect() as db:
                if db.execute(f"SELECT 1 FROM jobs WHERE {_ACTIVE} LIMIT 1").fetchone():
                    self._wake(owner)

    def get(self, job_id, project_id=None):
        for owner in _scope(project_id):
            with owner.connect() as db:
                row = db.execute(
                    f"SELECT {_FIELDS}, result FROM jobs WHERE id=?", (job_id,)
                ).fetchone()
            if row:
                data = dict(row, project_id=owner.id)
                data["running"] = data["state"] in {"pending", "running"}
                result = data.pop("result")
                if result is not None:
                    data["result"] = json.loads(result)
                return data
        return {}

    def log(self, owner_id, job_id, after, before):
        return job_log.read(project(owner_id), job_id, after, before)

    def items(self, project_id=None, limit=None):
        """Return lightweight rows. A history limit never hides active work."""
        history, active = [], []
        where = f"WHERE NOT ({_ACTIVE})" if limit is not None else ""
        for owner in _scope(project_id):
            with owner.connect() as db:
                recent = db.execute(
                    f"SELECT {_FIELDS} FROM jobs {where} ORDER BY created DESC, id DESC LIMIT ?",
                    (-1 if limit is None else limit,),
                )
                history.extend(dict(row, project_id=owner.id) for row in recent)
                if limit is not None:
                    running = db.execute(f"SELECT {_FIELDS} FROM jobs WHERE {_ACTIVE}")
                    active.extend(dict(row, project_id=owner.id) for row in running)
        history.sort(key=self._sort_key, reverse=True)
        return sorted(history[:limit] + active, key=self._sort_key, reverse=True) if active else history[:limit]

    @staticmethod
    def _sort_key(row):
        return row["created"], row["id"]

    def busy(self, post=None, project_id=None):
        sql = f"SELECT 1 FROM jobs WHERE {_ACTIVE}"
        if post is not None:
            sql += " AND project=?"
        for owner in _scope(project_id):
            with owner.connect() as db:
                if db.execute(sql + " LIMIT 1", () if post is None else (post,)).fetchone():
                    return True
        return False

    @contextmanager
    def removing_post(self, post, project_id):
        """Delete history and trash the post atomically before a worker can claim it."""
        with project(project_id).connect() as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute(
                "SELECT 1 FROM jobs WHERE project=? AND state='running' LIMIT 1", (post,)
            ).fetchone():
                raise ValueError("Wacht tot de lopende taak voor deze post klaar is.")
            db.execute("DELETE FROM jobs WHERE project=?", (post,))
            yield db

    def launch(self, cmd):
        self.launch_many([cmd])

    def launch_many(self, commands):
        """Insert a whole selection in order, before the project worker can claim it."""
        owner = project(commands[0]["project_id"])
        rows = []
        for cmd in commands:
            job_id = cmd["id"]
            if not isinstance(job_id, str) or not job_id or cmd["project_id"] != owner.id:
                raise ValueError("Controleer het project en de opdracht-id.")
            command = json.dumps(cmd, ensure_ascii=False, allow_nan=False)
            rows.append((job_id, cmd["action"], cmd.get("project"), cmd.get("title") or "",
                         time.time(), command))
        with owner.connect() as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.executemany(
                """
                INSERT INTO jobs(id, action, project, title, state, message, created, command)
                VALUES (?, ?, ?, ?, 'pending', 'In de wachtrij', ?, ?)
                ON CONFLICT(id) DO NOTHING
                """,
                rows,
            )
        self._wake(owner)

    def _wake(self, owner):
        with self.lock:
            worker = self._workers.setdefault(owner.id, _Worker())
        # Synchronize only with this project's idle transition.
        with worker.lock:
            if worker.thread is None or not worker.thread.is_alive():
                worker.thread = threading.Thread(
                    target=self._drain, args=(owner, worker), daemon=True,
                    name=f"instarocket-{owner.id}",
                )
                worker.thread.start()

    def _drain(self, owner, worker):
        # A separate, empty SQLite file acts as an OS-released cross-process lease.
        # The application database stays available throughout rendering.
        with closing(sqlite3.connect(owner.root / ".worker.sqlite3", timeout=1)) as lease:
            while True:
                try:
                    lease.execute("BEGIN EXCLUSIVE")
                    break
                except sqlite3.OperationalError as exc:
                    if exc.sqlite_errorcode != sqlite3.SQLITE_BUSY:
                        raise
            completed = None
            while True:
                with worker.lock:
                    with owner.connect() as db:
                        entry = self._advance(db, completed)
                    if entry is None:
                        lease.close()
                        worker.thread = None
                        return
                completed = self._execute(owner, entry["id"], entry["command"])

    @staticmethod
    def _advance(db, completed):
        if completed is None:
            db.execute(
                """
                UPDATE jobs SET state='failed', message='Onderbroken', finished=?,
                    command=CASE WHEN action='revoice' THEN command ELSE '{}' END,
                    error='Studio is gestopt tijdens deze taak. Controleer het resultaat en hervat zo nodig handmatig.'
                WHERE state='running'
                """,
                (time.time(),),
            )
        else:
            db.execute(
                """UPDATE jobs SET state=?, message=?, error=?, result=?, finished=?,
                   command=CASE WHEN action='revoice' THEN command ELSE '{}' END WHERE id=?""",
                completed,
            )
        # The state index orders equal keys by insertion rowid, independent of clock changes.
        return db.execute(
            """UPDATE jobs SET state='running', message='Starten…', started=?
               WHERE rowid=(SELECT rowid FROM jobs WHERE state='pending' ORDER BY rowid LIMIT 1)
               RETURNING id, command""",
            (time.time(),),
        ).fetchone()

    def _execute(self, owner, job_id, command):
        try:
            with job_log.capture(owner, job_id) as progress:
                result = self.runner(json.loads(command) | {"project_id": owner.id}, progress)
            encoded = json.dumps(result, ensure_ascii=False, allow_nan=False)
            return "succeeded", "Voltooid", "", encoded, time.time(), job_id
        except Exception as exc:  # noqa: BLE001 - a failed task must not block later jobs
            error = str(exc)[:600] or type(exc).__name__
            return "failed", "Mislukt", error, None, time.time(), job_id
