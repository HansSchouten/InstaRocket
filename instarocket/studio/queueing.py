"""One durable, serial production queue, with project-specific views."""

import json
import sqlite3
import threading
import time
import weakref
from contextlib import ExitStack, closing, contextmanager
from pathlib import Path

_FIELDS = (
    "id, action, project_id, project, title, state, message, error, created, started, finished"
)
_ACTIVE = "state IN ('pending', 'running')"
_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    seq INTEGER PRIMARY KEY,
    id TEXT NOT NULL UNIQUE,
    action TEXT NOT NULL,
    project_id TEXT, project TEXT, title TEXT NOT NULL,
    state TEXT NOT NULL, message TEXT NOT NULL, error TEXT NOT NULL DEFAULT '',
    created REAL NOT NULL, started REAL, finished REAL,
    command TEXT, result TEXT
);
CREATE INDEX IF NOT EXISTS jobs_by_state ON jobs(state, seq);
"""


class _Gate:
    """Share the lock and worker across local handles to the same directory."""

    def __init__(self):
        self.lock = threading.RLock()
        self.active = False
        self.handlers = {}


_gates = weakref.WeakValueDictionary()
_gates_lock = threading.Lock()


class Jobs:
    """FIFO by insertion order. Only explicit commands are eligible for execution.

    A second SQLite file provides a process-wide worker lease. Holding a lock on
    the jobs database during a long render would block progress and new requests.
    SQLite releases the lease automatically if the process dies. Only then may a
    successor fail the interrupted task and pick up the remaining queued work.
    """

    def __init__(self, path=None, runner=None, *, live_posts=None):
        self.runner = runner
        self.path = Path(path).resolve() if path is not None else None
        if self.path is None:
            self._gate = _Gate()
            self._memory = sqlite3.connect(
                ":memory:", isolation_level=None, check_same_thread=False
            )
            weakref.finalize(self, self._memory.close)
        else:
            self.path.mkdir(exist_ok=True, parents=True)
            with _gates_lock:
                self._gate = _gates.setdefault(self.path, _Gate())
        self.lock = self._gate.lock
        with self.lock:
            with self._db() as db:
                db.executescript(_SCHEMA)
            if live_posts is not None:
                self.prune_posts(live_posts)
            if self.runner and self.busy():
                self._wake()

    @contextmanager
    def _db(self):
        with self.lock, ExitStack() as stack:
            if self.path is None:
                db = self._memory
            else:
                db = stack.enter_context(
                    closing(
                        sqlite3.connect(
                            self.path / "queue.sqlite3",
                            isolation_level=None,
                            timeout=10,
                        )
                    )
                )
            db.row_factory = sqlite3.Row
            yield db

    @property
    def seen(self):
        with self._db() as db:
            return {r[0] for r in db.execute("SELECT id FROM jobs")}

    @property
    def status(self):
        """Compatibility view for clients monitoring one command at a time."""
        with self._db() as db:
            row = db.execute(f"""
                SELECT {_FIELDS}, result FROM jobs
                ORDER BY CASE state WHEN 'running' THEN 0 WHEN 'pending' THEN 1 ELSE 2 END,
                         CASE WHEN state='pending' THEN seq ELSE -seq END LIMIT 1
            """).fetchone()
            return self._detail(row)

    @staticmethod
    def _detail(row):
        if row is None:
            return {}
        data = dict(row)
        data["running"] = data["state"] in {"pending", "running"}
        result = data.pop("result")
        if result is not None:
            data["result"] = json.loads(result)
        return data

    def get(self, job_id):
        with self._db() as db:
            return self._detail(
                db.execute(f"SELECT {_FIELDS}, result FROM jobs WHERE id=?", (job_id,)).fetchone()
            )

    def items(self, project_id=None):
        where, values = ("", ()) if project_id is None else ("WHERE project_id=?", (project_id,))
        with self._db() as db:
            rows = db.execute(f"SELECT {_FIELDS} FROM jobs {where} ORDER BY seq DESC", values)
            return [dict(row) for row in rows]

    def busy(self, post=None, project_id=None):
        sql = f"SELECT 1 FROM jobs WHERE {_ACTIVE}"
        values = []
        if post is not None:
            sql += " AND project=?"
            values.append(post)
        if project_id is not None:
            sql += " AND project_id=?"
            values.append(project_id)
        with self._db() as db:
            return db.execute(sql + " LIMIT 1", values).fetchone() is not None

    def prune_posts(self, live_posts):
        """Remove orphaned jobs across all projects before resuming the queue."""
        with self._db() as db:
            removed = db.execute(
                """DELETE FROM jobs WHERE project IS NOT NULL AND project != ''
                   AND state != 'running' AND project NOT IN (SELECT value FROM json_each(?))
                   RETURNING id""",
                (json.dumps(list(live_posts)),),
            ).fetchall()
            for row in removed:
                self._gate.handlers.pop(row["id"], None)
            return len(removed)

    @contextmanager
    def removing_post(self, post):
        """Keep pending work from starting while the workspace saves the deletion."""
        with self._db() as db, db:
            db.execute("BEGIN IMMEDIATE")
            rows = db.execute("SELECT id, state FROM jobs WHERE project=?", (post,)).fetchall()
            if any(row["state"] == "running" for row in rows):
                raise ValueError("Wacht tot de lopende taak voor deze post klaar is.")
            db.execute("DELETE FROM jobs WHERE project=?", (post,))
            yield
        for row in rows:
            self._gate.handlers.pop(row["id"], None)

    def launch(self, cmd, work=None):
        job_id = cmd["id"]
        if not isinstance(job_id, str) or not job_id:
            raise ValueError("Geef de opdracht een unieke id.")
        if work is None and self.runner is None:
            raise ValueError("Geen uitvoerder voor deze opdracht.")
        with self.lock:
            # Legacy, one-off callables have no reconstructible command.
            if work is not None and self.path is None and self.busy(cmd.get("project")):
                if job_id in self.seen:
                    return
                raise ValueError("Er loopt al een taak voor deze post.")
            command = (
                None if work is not None else json.dumps(cmd, ensure_ascii=False, allow_nan=False)
            )
            with self._db() as db:
                added = db.execute(
                    """
                    INSERT INTO jobs(id, action, project_id, project, title, state, message, created, command)
                    VALUES (?, ?, ?, ?, ?, 'pending', 'In de wachtrij', ?, ?)
                    ON CONFLICT(id) DO NOTHING
                """,
                    (
                        job_id,
                        cmd["action"],
                        cmd.get("project_id"),
                        cmd.get("project"),
                        cmd.get("title") or "",
                        time.time(),
                        command,
                    ),
                ).rowcount
            if added:
                # Prefer the submitting handle's handler in this process. A
                # different process or restart falls back to its own runner.
                self._gate.handlers[job_id] = work if work is not None else self.runner
                self._wake()

    def _wake(self):
        if not self._gate.active:
            self._gate.active = True
            try:
                threading.Thread(target=self._drain, name="instarocket-queue", daemon=True).start()
            except RuntimeError:
                self._gate.active = False
                raise

    def _stop(self):
        with self.lock:
            self._gate.active = False

    def _drain(self):
        with ExitStack() as stack:
            stack.callback(self._stop)
            if self.path is not None:
                lease = stack.enter_context(
                    closing(sqlite3.connect(self.path / "queue.worker", timeout=1))
                )
                while True:
                    try:
                        lease.execute("BEGIN EXCLUSIVE")
                        break
                    except sqlite3.OperationalError as exc:
                        if exc.sqlite_errorcode != sqlite3.SQLITE_BUSY:
                            raise
            completed = None
            while True:
                with self.lock:
                    entry = self._advance(completed)
                    if entry is None:
                        # No lost wakeup if a command arrives as the worker exits.
                        self._gate.handlers.clear()
                        stack.close()
                        return
                    default = self.runner if entry["command"] is not None else None
                    handler = self._gate.handlers.pop(entry["id"], default)
                completed = self._execute(entry["id"], entry["command"], handler)

    def _advance(self, completed):
        with self._db() as db:
            if completed is None:
                db.execute(
                    """
                    UPDATE jobs SET state='failed', message='Onderbroken', command=NULL, finished=?,
                        error='Studio is gestopt tijdens deze taak. Controleer het resultaat en hervat zo nodig handmatig.'
                    WHERE state='running'
                """,
                    (time.time(),),
                )
            else:
                db.execute(
                    """
                    UPDATE jobs SET state=?, message=?, error=?, result=?, finished=?, command=NULL
                    WHERE id=?
                """,
                    completed,
                )
            return db.execute(
                """UPDATE jobs SET state='running', message='Starten…', started=?
                   WHERE seq=(SELECT seq FROM jobs WHERE state='pending' ORDER BY seq LIMIT 1)
                   RETURNING id, command""",
                (time.time(),),
            ).fetchone()

    def _execute(self, job_id, command, handler):
        def progress(message):
            with self._db() as db:
                db.execute(
                    "UPDATE jobs SET message=? WHERE id=? AND state='running'",
                    (str(message)[:600], job_id),
                )

        try:
            if handler is None:
                raise ValueError("Deze eenmalige opdracht kon niet worden hervat.")
            if command is None:
                result = handler(progress)
            else:
                result = handler(json.loads(command), progress)
            encoded = json.dumps(result, ensure_ascii=False, allow_nan=False)
            return ("succeeded", "Voltooid", "", encoded, time.time(), job_id)
        except Exception as exc:  # noqa: BLE001 - a failed task must not block later jobs
            return (
                "failed",
                "Mislukt",
                str(exc)[:600] or type(exc).__name__,
                None,
                time.time(),
                job_id,
            )
