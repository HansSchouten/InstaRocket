"""Project-local event history, indexed by run rather than by post."""

import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime

from instarocket.diagnostics.event_text import describe
from instarocket.diagnostics.log import event_sink


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS job_events (
            id INTEGER PRIMARY KEY,
            job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
            time REAL NOT NULL, kind TEXT NOT NULL, message TEXT NOT NULL, details TEXT NOT NULL DEFAULT ''
        );
        CREATE INDEX IF NOT EXISTS events_by_job ON job_events(job_id,id);
        CREATE TRIGGER IF NOT EXISTS job_queued AFTER INSERT ON jobs
        BEGIN
            INSERT INTO job_events(job_id,time,kind,message)
            VALUES(NEW.id,NEW.created,'progress','In de wachtrij');
        END;
        CREATE TRIGGER IF NOT EXISTS job_status AFTER UPDATE OF state ON jobs
        WHEN OLD.state != NEW.state
        BEGIN
            INSERT INTO job_events(job_id,time,kind,message,details)
            VALUES(NEW.id,COALESCE(NEW.finished,NEW.started),
                CASE NEW.state WHEN 'failed' THEN 'error' WHEN 'succeeded' THEN 'success' ELSE 'start' END,
                NEW.message,NEW.error);
        END;
    """)


def append(db, job_id, event):
    at = datetime.fromisoformat(event["time"]).timestamp() if event.get("time") else time.time()
    db.execute("INSERT INTO job_events(job_id,time,kind,message,details) VALUES (?,?,?,?,?)",
               (job_id, at, *describe(event)))


@contextmanager
def capture(owner, job_id):
    with owner.connect() as db:
        def update(message):
            db.execute("UPDATE jobs SET message=? WHERE id=? AND state='running'",
                       (str(message)[:600], job_id))

        def record(event):
            try:
                if event["event"] == "start":
                    update(event.get("status") or event["name"])
                elif event["event"] == "progress" and event.get("status"):
                    update(event["status"])
                append(db, job_id, event)
            except sqlite3.Error:
                # The full timeline is already on disk. A log write must not kill a render.
                return

        def progress(message):
            record({"event": "progress", "message": str(message), "status": str(message)})

        token = event_sink.set(record)
        try:
            yield progress
        finally:
            event_sink.reset(token)


def read(owner, job_id, after=0, before=0):
    if any(type(n) is not int or n < 0 for n in (after, before)) or (after and before):
        raise ValueError("Ongeldige positie in het logboek.")
    direction = "id > ? ORDER BY id ASC" if after else "id < ? ORDER BY id DESC"
    with owner.connect() as db:
        db.execute("BEGIN")
        job = db.execute("SELECT state FROM jobs WHERE id=?", (job_id,)).fetchone()
        if not job:
            raise ValueError("Deze opdracht bestaat niet meer.")
        rows = db.execute(f"""SELECT id,time,kind,message,details FROM job_events
                             WHERE job_id=? AND {direction} LIMIT 61""",
                          (job_id, after or before or 2**63 - 1)).fetchall()
    entries = [dict(row) for row in rows[:60]]
    if after:
        entries.reverse()
    return {"job_id": job_id, "owner_id": owner.id, "state": job["state"],
            "entries": entries, "more": len(rows) > 60}
