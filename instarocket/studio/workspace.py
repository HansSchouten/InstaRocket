"""Indexed project metadata. Production files are opened only for a selected post."""

import json
import math
import uuid
from contextlib import ExitStack
from datetime import UTC, datetime
from functools import cached_property

from instarocket.projects import name_project, project, projects
from instarocket.rendering.video import FPS, validate_dimensions
from instarocket.storage import digest, load, stamp
from instarocket.voice.synthesis import check_voice

from . import planner, trash
from .blueprint import make_blueprint, materialize, music_settings, scene_source, text
from .editor import BASE_FILES, Studio, contact_image

DEFAULT_MODEL = "gpt-6.3-astra"
STATUSES = ("concept", "ingepland", "geplaatst")


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def weekdays(values):
    if not isinstance(values, list) or any(
        type(day) is not int or not 0 <= day <= 6 for day in values
    ):
        raise ValueError("Kies geldige weekdagen van maandag tot en met zondag.")
    return sorted(set(values))


def label(value):
    text = " ".join(value.split()) if isinstance(value, str) else ""
    if not text:
        raise ValueError("Vul een naam in.")
    return text


def settings(data):
    width, height = validate_dimensions(data.get("width", 1080), data.get("height", 1920))
    duration = data["duration"]
    if type(duration) not in (int, float) or not math.isfinite(duration) or round(duration * FPS) < 1:
        raise ValueError("Kies een duur van minstens één frame.")
    duration = round(duration * FPS) / FPS
    return {
        "duration": duration,
        "width": width,
        "height": height,
        "voice": check_voice(data.get("voice", "")),
        **music_settings(data),
        "finishing": text(data.get("finishing", ""), "AI-regie"),
    }


def post_settings(data):
    mode = data["mode"]
    if mode not in ("auto", "web", "hybrid", "ai", "graphic"):
        raise ValueError("Onbekende beeldbron.")
    return settings(data) | {"mode": mode}


def draft_info(draft, studio, library):
    return [
        {
            **s,
            "source": scene_source(studio, s, library.get(s["file"])),
        }
        for s in draft["scenes"]
    ]


def register_cli(owner, key, settings_dict):
    """CLI and Studio register their posts in the same catalogue."""
    with owner.write() as db:
        prompt = settings_dict["prompt"]
        db.execute("""INSERT INTO posts (id,title,prompt,settings,created)
                      VALUES (?,?,?,?,?)""",
                   (key, prompt.strip().splitlines()[0][:120], prompt,
                    encode(post_settings(settings_dict)), stamp()))


def refresh_post(owner, key):
    """Update the index for this post only, after generation, rendering or a version change."""
    root = owner.post_path(key)
    stage, summary = "idea", {}
    if all((root / filename).is_file() for filename in BASE_FILES):
        stage = "ready"
        studio = Studio(owner, key)
        versions = [*studio.versions(), "original"]
        final = studio.final_version()
        version = final or versions[0]
        chosen = studio.draft_for(version)
        summary = dict(
            version=version, versions=versions, final=final,
            width=chosen["width"], height=chosen["height"],
            duration=sum(s["frames"] for s in chosen["scenes"]) / FPS,
            count=len(chosen["scenes"]), voice=chosen.get("voice", ""), **music_settings(chosen),
        )
    elif (root / "storyboard.json").is_file() and (root / "project.json").is_file():
        stage = "plan"
        project_data = load(root / "project.json")
        summary.update(count=len(load(root / "storyboard.json")["scenes"]),
                       width=project_data["width"], height=project_data["height"],
                       duration=project_data["duration"], voice=project_data.get("voice", ""),
                       **music_settings(project_data))
    with owner.write() as db:
        db.execute("UPDATE posts SET stage=?,summary=? WHERE id=? AND deleted_at IS NULL",
                   (stage, encode(summary), key))


class Workspace:
    """One short-lived view of one project; no historical media discovery."""

    def __init__(self, project_id=None):
        self.projects = {k: item.name for k, item in projects().items()}
        self.default_project = next(iter(self.projects))
        self.owner = project(project_id if project_id is not None else self.default_project)
        self.id = self.owner.id

    @cached_property
    def post_types(self):
        with self.owner.connect() as db:
            items = {
                r["id"]: dict(r, days=[])
                for r in db.execute("SELECT id,name FROM post_types ORDER BY rowid")
            }
            for key, day in db.execute("SELECT post_type_id,weekday FROM weekly_schedule ORDER BY weekday"):
                if key in items:
                    items[key]["days"].append(day)
        return items

    @cached_property
    def blueprints(self):
        with self.owner.connect() as db:
            return {
                r["id"]: dict(json.loads(r["design"]), id=r["id"], post_type_id=r["post_type_id"], name=r["name"])
                for r in db.execute("SELECT * FROM blueprints ORDER BY rowid DESC")
            }

    def post_type(self, key, *, optional=False):
        if optional and key in (None, ""):
            return None
        if not isinstance(key, str) or key not in self.post_types:
            raise ValueError("Kies een posttype binnen dit project.")
        return key

    def post(self, key, *, trashed=False):
        self.owner.post_path(key)
        with self.owner.connect() as db:
            row = db.execute("SELECT * FROM posts WHERE id=?", (key,)).fetchone()
        if not row or bool(row["deleted_at"]) != trashed:
            raise ValueError("De post is niet beschikbaar binnen dit project.")
        return dict(row, **json.loads(row["settings"]), when=row["scheduled"],
                    blueprint=json.loads(row["blueprint_snapshot"]) if row["blueprint_snapshot"] else None)

    def details(self, key):
        post = self.post(key)
        history = {}
        if post["stage"] == "ready":
            studio = Studio(self.owner, key)
            history["original"] = {"voice": studio.project.get("voice", "")}
            for v in studio.versions():
                ready = load(studio.version(v) / "ready.json")
                history[v] = {k: ready.get(k, "") for k in ("prompt", "base_version")}
                history[v]["voice"] = ready.get("voice", "")
        return {"id": key, "prompt": post["prompt"], "history": history}

    def covers(self, keys):
        if not isinstance(keys, list) or len(keys) > 24 or not all(isinstance(k, str) for k in keys):
            raise ValueError("Ongeldige selectie van voorvertoningen.")
        with self.owner.connect() as db:
            selected = db.execute("""SELECT id, summary FROM posts WHERE stage='ready'
                AND deleted_at IS NULL AND id IN (SELECT value FROM json_each(?))""",
                (encode(keys),)).fetchall()
        covers = {}
        for row in selected:
            root = self.owner.post_path(row["id"])
            version = json.loads(row["summary"])["version"]
            folder = root if version == "original" else root / "renders" / version
            path = folder / "cover.jpg"
            if path.resolve().is_relative_to(root) and path.is_file():
                try:
                    covers[row["id"]] = contact_image(path, small=True)
                except OSError:
                    continue
        return covers

    def set_trashed(self, key, trashed, jobs):
        post = self.post(key, trashed=not trashed)
        if not trashed and trash.expired(post["deleted_at"]):
            raise ValueError("De hersteltermijn van zeven dagen is verstreken.")
        transaction = jobs.removing_post(key, self.id) if trashed else self.owner.write()
        with ExitStack() as rollback:
            with transaction as db:
                at = datetime.now(UTC).isoformat(timespec="microseconds") if trashed else None
                changed = db.execute("UPDATE posts SET deleted_at=? WHERE id=? AND deleted_at IS ?",
                                     (at, key, post["deleted_at"]))
                if not changed.rowcount:
                    raise ValueError("De post is intussen gewijzigd.")
                if trashed:
                    db.execute("UPDATE project SET revision=revision+1")
                source = self.owner.post_path(key, trashed=not trashed)
                target = self.owner.post_path(key, trashed=trashed)
                if target.exists():
                    raise ValueError(f"Deze postmap bestaat al: {target.name}")
                # Ideas may have no files yet. Undo a rename if SQLite fails to commit.
                if source.exists():
                    source.rename(target)
                    rollback.callback(target.rename, source)
            rollback.pop_all()
        return {"post": key}

    def project_name(self, cmd):
        key = cmd.get("target_project")
        if key and key != self.id:
            raise ValueError("Wissel eerst naar het project dat je wilt hernoemen.")
        return {"project_id": name_project(label(cmd["name"]), key)}

    def save_post_type(self, cmd):
        key = self.post_type(cmd.get("post_type_id"), optional=True)
        name = label(cmd["name"])
        with self.owner.write() as db:
            if db.execute("SELECT 1 FROM post_types WHERE name=? AND id IS NOT ?", (name, key)).fetchone():
                raise ValueError("Dit posttype bestaat al in dit project.")
            if key:
                if not db.execute("UPDATE post_types SET name=? WHERE id=?", (name, key)).rowcount:
                    raise ValueError("Dit posttype bestaat niet meer.")
            else:
                key = uuid.uuid4().hex
                db.execute("INSERT INTO post_types(id,name) VALUES (?,?)", (key, name))
        return {"post_type_id": key}

    def delete_post_type(self, cmd):
        key = self.post_type(cmd.get("post_type_id"))
        with self.owner.write() as db:
            row = db.execute("""SELECT name,
                (SELECT COUNT(*) FROM posts WHERE post_type_id=t.id AND deleted_at IS NULL) AS posts,
                (SELECT COUNT(*) FROM posts WHERE post_type_id=t.id AND deleted_at IS NOT NULL) AS trash,
                (SELECT COUNT(*) FROM blueprints WHERE post_type_id=t.id) AS blueprints
                FROM post_types t WHERE id=?""", (key,)).fetchone()
            if not row or dict(row) != cmd.get("confirmation"):
                raise ValueError("Het posttype is intussen gewijzigd. Open de bevestiging opnieuw.")
            # Keep all content. SQLite clears the links and removes the weekly schedule.
            db.execute("DELETE FROM post_types WHERE id=?", (key,))
            for day, raw in db.execute("SELECT day,entry FROM calendar").fetchall():
                entry = json.loads(raw)
                if key in entry["post_type_ids"]:
                    entry["post_type_ids"].remove(key)
                    db.execute("UPDATE calendar SET entry=? WHERE day=?", (encode(entry), day))
        return {"deleted_post_type_id": key}

    def weekday(self, cmd):
        day = weekdays([cmd.get("day")])[0]
        keys = cmd.get("post_type_ids")
        if not isinstance(keys, list):
            raise ValueError("Kies de posttypes voor deze dag.")
        selected = {self.post_type(key) for key in keys}
        with self.owner.write() as db:
            db.execute("DELETE FROM weekly_schedule WHERE weekday=?", (day,))
            db.executemany("INSERT INTO weekly_schedule(post_type_id,weekday) VALUES (?,?)",
                           [(key, day) for key in selected])
        return {"day": day}

    def calendar_exception(self, cmd):
        day, entry = planner.parse_exception(cmd, self.post_type)
        with self.owner.write() as db:
            if entry is None:
                db.execute("DELETE FROM calendar WHERE day=?", (day,))
            else:
                db.execute("INSERT OR REPLACE INTO calendar VALUES (?,?)", (day, encode(entry)))
        return {"date": day}

    def metadata(self, cmd):
        post = self.post(cmd["post"])
        status = cmd["status"]
        if status not in STATUSES:
            raise ValueError("Ongeldige status.")
        when = cmd.get("when", "") if status != "concept" else ""
        if when:
            try:
                when = datetime.strptime(when, "%Y-%m-%dT%H:%M").isoformat(timespec="minutes")
            except (TypeError, ValueError) as exc:
                raise ValueError("Kies een geldige datum en tijd.") from exc
        post_type_id = self.post_type(cmd.get("post_type_id"), optional=True)
        with self.owner.write() as db:
            db.execute("""UPDATE posts SET status=?, scheduled=?, planned_date=?, post_type_id=?, title=?
                          WHERE id=? AND deleted_at IS NULL""",
                       (status, when, planner.concept_date(cmd, post, status), post_type_id,
                        label(cmd["title"]), post["id"]))
        return {"post": post["id"], "post_type_id": post_type_id}

    def idea(self, cmd):
        post_type_id = self.post_type(cmd.get("post_type_id"), optional=True)
        key = cmd.get("post") or "reel-" + stamp()
        current = self.post(key) if cmd.get("post") else {"status": "concept"}
        if current.get("stage", "idea") != "idea":
            raise ValueError("Deze post heeft al een storyboard. Maak een variant.")
        prompt = cmd["prompt"].strip() if isinstance(cmd.get("prompt"), str) else ""
        if not prompt:
            raise ValueError("Geef een onderwerp op.")
        title = label(cmd.get("title", "").strip() or prompt.splitlines()[0][:80])
        blueprint_id = cmd.get("blueprint_id") or None
        bp = None
        if cmd.get("keep_snapshot") and current.get("blueprint"):
            blueprint_id = current["blueprint_id"]
            bp = current["blueprint"]
        elif blueprint_id:
            template = self.blueprints.get(blueprint_id)
            if not template:
                raise ValueError("De gekozen blueprint bestaat niet meer.")
            bp = {k: v for k, v in template.items() if k not in ("id", "post_type_id")}
        spec = post_settings(materialize(bp)) if bp else post_settings(cmd)
        date = planner.concept_date(cmd, current, current["status"])
        with self.owner.write() as db:
            fields = (post_type_id, title, prompt, date, blueprint_id, encode(spec), encode(bp) if bp else None, key)
            if cmd.get("post"):
                result = db.execute("""UPDATE posts SET post_type_id=?,title=?,prompt=?,planned_date=?,
                    blueprint_id=?,settings=?,blueprint_snapshot=? WHERE id=?
                    AND stage='idea' AND deleted_at IS NULL""", fields)
                if not result.rowcount:
                    raise ValueError("De post is intussen gewijzigd.")
            else:
                db.execute("""INSERT INTO posts (post_type_id,title,prompt,planned_date,blueprint_id,
                    settings,blueprint_snapshot,id,created) VALUES (?,?,?,?,?,?,?,?,?)""",
                    (*fields, stamp()))
        return {"post": key, "post_type_id": post_type_id}

    def plan_input(self, key):
        post = self.post(key)
        if post["stage"] != "idea":
            raise ValueError("Open het bestaande storyboard om verder te gaan.")
        return {
            **settings(post), "prompt": post["prompt"], "mode": post["mode"],
            "model": DEFAULT_MODEL, "music": None,
            "blueprint": post["blueprint"],
        }

    def blueprint(self, cmd):
        post_type_id = self.post_type(cmd.get("post_type_id"), optional=True)
        name = label(cmd["name"])
        key = cmd.get("blueprint_id") or uuid.uuid4().hex
        if any(
            v["post_type_id"] == post_type_id and v["name"].casefold() == name.casefold() and k != key
            for k, v in self.blueprints.items()
        ):
            raise ValueError("Deze blueprint bestaat al in dit posttype.")
        previous = self.blueprints.get(key)
        capture = None
        if cmd.get("blueprint_id"):
            if not previous:
                raise ValueError("Blueprint niet gevonden in dit project.")
            if digest(previous) != cmd.get("blueprint_revision"):
                raise ValueError("Deze blueprint is intussen gewijzigd. Vernieuw het overzicht.")
        elif cmd.get("post"):
            studio = Studio(self.owner, self.post(cmd["post"])["id"])
            draft = studio.draft_for(cmd["version"])
            if digest(draft) != cmd.get("snapshot"):
                raise ValueError("De montage is gewijzigd. Open de blueprint opnieuw.")
            capture = studio, draft, studio.library()
        bp = make_blueprint(cmd, previous, capture)
        with self.owner.write() as db:
            db.execute("""INSERT INTO blueprints(id,post_type_id,name,design) VALUES (?,?,?,?)
                          ON CONFLICT(id) DO UPDATE SET post_type_id=excluded.post_type_id,
                          name=excluded.name, design=excluded.design""",
                       (key, post_type_id, name, encode(bp)))
        return {"post_type_id": post_type_id, "blueprint_id": key}

    def overview(self):
        # The planner needs compact metadata across dates. Large documents, prompts,
        # render histories and media are fetched separately for selected records.
        with self.owner.connect() as db:
            rows = db.execute("""SELECT id,post_type_id,title,status,scheduled AS "when",planned_date,
                created,stage,blueprint_id,json_extract(blueprint_snapshot,'$.name') AS blueprint_name,
                settings,summary FROM posts
                WHERE deleted_at IS NULL ORDER BY created DESC""")
            posts = []
            for row in rows:
                post = dict(row)
                post.update(json.loads(post.pop("settings")))
                post.update(json.loads(post.pop("summary")))
                posts.append(post)
            deleted = [
                dict(r, expires_at=trash.expires_at(r["deleted_at"]))
                for r in db.execute("""SELECT id,title,post_type_id,status,deleted_at FROM posts
                                       WHERE deleted_at IS NOT NULL ORDER BY deleted_at DESC""")
            ]
            calendar = {day: json.loads(entry) for day, entry in db.execute("SELECT day,entry FROM calendar")}
        return {
            "projects": self.projects, "project_id": self.id,
            "calendar_exceptions": calendar, "post_types": list(self.post_types.values()),
            "posts": posts, "trash": deleted,
            "blueprints": [dict(materialize(bp), blueprint_revision=digest(bp)) for bp in self.blueprints.values()],
        }
