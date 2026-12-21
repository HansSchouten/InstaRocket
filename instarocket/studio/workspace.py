"""Indexed project metadata. Production files are opened only for a selected post."""

import json
import math
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from functools import cached_property

from instarocket.projects import name_project, project, projects
from instarocket.rendering.video import FPS, validate_dimensions
from instarocket.storage import digest, load, stamp
from instarocket.voice.catalog import DEFAULT_PIPER
from instarocket.voice.synthesis import check_voice

from . import planner, trash
from .blueprint import make_blueprint, materialize, scene_source
from .editor import BASE_FILES, Studio, contact_image

DEFAULT_MODEL = "gpt-6.3-astra"
STATUSES = ("concept", "ingepland", "geplaatst")
GROUP_DEFAULTS = {
    "width": 1080,
    "height": 1920,
    "duration": 30,
    "mode": "hybrid",
    "voice": DEFAULT_PIPER,
}


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def weekdays(values):
    if not isinstance(values, list) or any(
        type(day) is not int or not 0 <= day <= 6 for day in values
    ):
        raise ValueError("Kies geldige weekdagen van maandag tot en met zondag.")
    return sorted(set(values))


def label(value, limit=80):
    text = " ".join(value.split()) if isinstance(value, str) else ""
    if not text or len(text) > limit:
        raise ValueError(f"Vul een naam van maximaal {limit} tekens in.")
    return text


def settings(data):
    width, height = validate_dimensions(data.get("width", 1080), data.get("height", 1920))
    duration = data["duration"]
    if type(duration) not in (int, float) or not math.isfinite(duration) or duration < 9 / FPS:
        raise ValueError("Kies een duur van minstens 0,3 seconden.")
    duration = round(duration * FPS) / FPS
    return {
        "duration": duration,
        "width": width,
        "height": height,
        "voice": check_voice(data.get("voice", "")),
    }


def post_settings(data, *, free=False):
    mode = data["mode"]
    if mode not in ("web", "hybrid", "ai", "graphic"):
        raise ValueError("Onbekende beeldbron.")
    if free and mode == "graphic":
        mode = GROUP_DEFAULTS["mode"]
    return settings(data) | {"mode": mode}


def draft_info(draft, studio, library):
    return [
        {
            "uid": s["uid"],
            "title": s["title"],
            "frames": s["frames"],
            "motion": s["motion"],
            "source": scene_source(studio, s, library.get(s["file"])),
        }
        for s in draft["scenes"]
    ]


def register_cli(owner, key, settings_dict):
    """CLI and Studio register their posts in the same catalogue."""
    with owner.write() as db:
        group = db.execute("SELECT id FROM post_types WHERE name='CLI'").fetchone()
        folder = group["id"] if group else uuid.uuid4().hex
        if not group:
            db.execute("INSERT INTO post_types VALUES (?, 'CLI', '[]', '', ?)",
                       (folder, encode(GROUP_DEFAULTS)))
        settings_dict["folder"] = folder
        prompt = settings_dict["prompt"]
        db.execute("""INSERT INTO posts (id,folder,title,prompt,settings,created)
                      VALUES (?,?,?,?,?,?)""",
                   (key, folder, prompt.strip().splitlines()[0][:120], prompt,
                    encode(post_settings(settings_dict)), stamp()))


def refresh_post(owner, key):
    """Update the index for this post only, after generation, rendering or a version change."""
    root = owner.post_path(key)
    stage, summary = "idea", {}
    if (root / "storyboard.json").is_file() and (root / "project.json").is_file():
        stage = "plan"
    if all((root / filename).is_file() for filename in BASE_FILES):
        stage = "ready"
        studio = Studio(owner, key)
        versions = [*studio.versions(), "original"]
        final = studio.final_version()
        version = final or versions[0]
        chosen = studio.draft_for(version)
        summary = dict(
            version=version, versions=versions, final=final,
            duration=sum(s["frames"] for s in chosen["scenes"]) / FPS,
            count=len(chosen["scenes"]), voice=chosen.get("voice", ""),
        )
    with owner.write() as db:
        db.execute("UPDATE posts SET stage=?,summary=? WHERE id=? AND deleted_at IS NULL",
                   (stage, encode(summary), key))


@contextmanager
def _relocate():
    """Compensate for a failed database commit when renaming media directories."""
    moved = []

    def move(source, target):
        if target.exists():
            raise ValueError(f"Deze postmap bestaat al: {target.name}")
        if source.is_dir():
            source.rename(target)
            moved.append((source, target))

    try:
        yield move
    except Exception:
        for source, target in reversed(moved):
            target.rename(source)
        raise


class Workspace:
    """One short-lived view of one project; no historical media discovery."""

    def __init__(self, project_id=None):
        self.projects = {k: item.name for k, item in projects().items()}
        self.default_project = next(iter(self.projects))
        self.owner = project(project_id if project_id is not None else self.default_project)
        self.id = self.owner.id

    @cached_property
    def groups(self):
        with self.owner.connect() as db:
            return {
                r["id"]: dict(r, project_id=self.id, days=json.loads(r["days"]),
                              defaults=json.loads(r["defaults"]))
                for r in db.execute("SELECT * FROM post_types ORDER BY rowid")
            }

    @cached_property
    def types(self):
        with self.owner.connect() as db:
            return {
                r["id"]: dict(json.loads(r["design"]), id=r["id"], folder=r["folder"], name=r["name"])
                for r in db.execute("SELECT * FROM blueprints ORDER BY rowid DESC")
            }

    def folder(self, key):
        if not isinstance(key, str) or key not in self.groups:
            raise ValueError("Kies een posttype binnen dit project.")
        return key

    def post(self, key, *, trashed=False):
        self.owner.post_path(key)
        with self.owner.connect() as db:
            row = db.execute("SELECT * FROM posts WHERE id=?", (key,)).fetchone()
        if not row or bool(row["deleted_at"]) != trashed:
            raise ValueError("De post is niet beschikbaar binnen dit project.")
        return dict(row, **json.loads(row["settings"]), when=row["scheduled"],
                    blueprint=json.loads(row["blueprint"]) if row["blueprint"] else None)

    def details(self, key):
        post = self.post(key)
        history = {}
        if post["stage"] == "ready":
            studio = Studio(self.owner, key)
            for v in studio.versions():
                ready = load(studio.version(v) / "ready.json")
                history[v] = {k: ready.get(k, "") for k in ("prompt", "base_version")}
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
        with _relocate() as move, transaction as db:
            at = datetime.now(UTC).isoformat(timespec="microseconds") if trashed else None
            changed = db.execute("UPDATE posts SET deleted_at=? WHERE id=? AND deleted_at IS ?",
                                 (at, key, post["deleted_at"]))
            if not changed.rowcount:
                raise ValueError("De post is intussen gewijzigd.")
            if trashed:
                db.execute("UPDATE project SET revision=revision+1")
            move(self.owner.post_path(key, trashed=not trashed),
                 self.owner.post_path(key, trashed=trashed))
        return {"post": key}

    def project_name(self, cmd):
        key = cmd.get("target_project")
        if key and key != self.id:
            raise ValueError("Wissel eerst naar het project dat je wilt hernoemen.")
        return {"project_id": name_project(label(cmd["name"]), key)}

    def group_name(self, cmd):
        destination = project(cmd.get("destination") or self.id)
        key = self.folder(cmd["folder"]) if cmd.get("folder") else uuid.uuid4().hex
        previous = self.groups.get(key, {})
        name = label(cmd["name"])
        default = cmd.get("default_type", previous.get("default_type", ""))
        if not isinstance(default, str) or (default and self.types.get(default, {}).get("folder") != key):
            raise ValueError("Kies een blueprint van dit posttype.")
        days = weekdays(cmd.get("days", previous.get("days", [])))
        defaults = cmd.get("defaults", {})
        if not isinstance(defaults, dict) or not defaults.keys() <= GROUP_DEFAULTS.keys():
            raise ValueError("Ongeldige voorkeuren voor dit posttype.")
        preferences = post_settings(previous.get("defaults", GROUP_DEFAULTS) | defaults, free=True)
        with _relocate() as move, self.owner.write() as db:
            target = "main"
            if destination != self.owner:
                db.execute("ATTACH DATABASE ? AS dest", (str(destination.database),))
                target = "dest"
            if db.execute(f"SELECT 1 FROM {target}.post_types WHERE name=? AND id!=?", (name, key)).fetchone():
                raise ValueError("Dit posttype bestaat al in het doelproject.")
            db.execute(f"""INSERT INTO {target}.post_types VALUES (?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET name=excluded.name, days=excluded.days,
                default_type=excluded.default_type, defaults=excluded.defaults""",
                (key, name, encode(days), default, encode(preferences)))
            if target == "dest" and previous:
                self._transfer(db, key, destination, move)
        return {"project_id": destination.id, "folder": key}

    def _transfer(self, db, folder, destination, move):
        """An explicit move transfers both the records and their media."""
        for row in db.execute("SELECT id,deleted_at FROM posts WHERE folder=?", (folder,)):
            key, deleted = row["id"], bool(row["deleted_at"])
            move(self.owner.post_path(key, trashed=deleted), destination.post_path(key, trashed=deleted))
        for table, condition in (
            ("blueprints", "folder=?"),
            ("jobs", "project IN (SELECT id FROM main.posts WHERE folder=?)"),
            ("posts", "folder=?"),
        ):
            db.execute(f"INSERT INTO dest.{table} SELECT * FROM main.{table} WHERE {condition}", (folder,))
            db.execute(f"DELETE FROM main.{table} WHERE {condition}", (folder,))
        db.execute("DELETE FROM main.post_types WHERE id=?", (folder,))
        db.execute("UPDATE dest.project SET revision=revision+1")
        for day, raw in db.execute("SELECT day,entry FROM main.calendar").fetchall():
            entry = json.loads(raw)
            if folder in entry["folders"]:
                entry["folders"].remove(folder)
                db.execute("UPDATE main.calendar SET entry=? WHERE day=?", (encode(entry), day))

    def weekday(self, cmd):
        day = weekdays([cmd.get("day")])[0]
        folders = cmd.get("folders")
        if not isinstance(folders, list):
            raise ValueError("Kies de posttypes voor deze dag.")
        selected = {self.folder(key) for key in folders}
        with self.owner.write() as db:
            for key, group in self.groups.items():
                days = set(group["days"])
                if key in selected:
                    days.add(day)
                else:
                    days.discard(day)
                db.execute("UPDATE post_types SET days=? WHERE id=?", (encode(sorted(days)), key))
        return {"day": day}

    def calendar_exception(self, cmd):
        day, entry = planner.parse_exception(cmd, self.folder)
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
        folder = self.folder(cmd.get("folder"))
        with self.owner.write() as db:
            db.execute("""UPDATE posts SET status=?, scheduled=?, planned_date=?, folder=?, title=?
                          WHERE id=? AND deleted_at IS NULL""",
                       (status, when, planner.concept_date(cmd, post, status), folder,
                        label(cmd["title"], 120), post["id"]))
        return {"post": post["id"], "folder": folder}

    def idea(self, cmd):
        folder = self.folder(cmd.get("folder"))
        key = cmd.get("post") or "reel-" + stamp()
        current = self.post(key) if cmd.get("post") else {"status": "concept"}
        if current.get("stage", "idea") != "idea":
            raise ValueError("Deze post heeft al een storyboard. Maak een variant.")
        prompt = cmd["prompt"].strip() if isinstance(cmd.get("prompt"), str) else ""
        if not prompt or len(prompt) > 32000:
            raise ValueError("Geef een onderwerp van 1 tot 32.000 tekens op.")
        title = label(cmd.get("title", "").strip() or prompt.splitlines()[0][:80], 120)
        type_id = cmd.get("type_id") or ""
        bp = None
        if type_id:
            previous = current.get("blueprint") or {}
            bp = previous if type_id == previous.get("id") else self.types.get(type_id)
            if not bp or bp["folder"] != folder:
                raise ValueError("Kies een blueprint van dit posttype.")
        spec = (post_settings(materialize(bp)) if bp else
                post_settings(self.groups[folder]["defaults"] | cmd, free=True))
        date = planner.concept_date(cmd, current, current["status"])
        with self.owner.write() as db:
            fields = (folder, title, prompt, date, type_id, (bp or {}).get("name", ""),
                      encode(spec), encode(bp) if bp else None, key)
            if cmd.get("post"):
                result = db.execute("""UPDATE posts SET folder=?,title=?,prompt=?,planned_date=?,
                    type_id=?,type_name=?,settings=?,blueprint=? WHERE id=?
                    AND stage='idea' AND deleted_at IS NULL""", fields)
                if not result.rowcount:
                    raise ValueError("De post is intussen gewijzigd.")
            else:
                db.execute("""INSERT INTO posts (folder,title,prompt,planned_date,type_id,
                    type_name,settings,blueprint,id,created) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    (*fields, stamp()))
        return {"post": key, "folder": folder}

    def plan_input(self, key):
        post = self.post(key)
        if post["stage"] != "idea":
            raise ValueError("Open het bestaande storyboard om verder te gaan.")
        return {
            **settings(post), "prompt": post["prompt"], "mode": post["mode"],
            "model": DEFAULT_MODEL, "max_extra_ai": 2, "music": None,
            "blueprint": post["blueprint"], "folder": post["folder"],
        }

    def blueprint(self, cmd):
        folder = self.folder(cmd.get("folder"))
        name = label(cmd["name"])
        key = cmd.get("type_id") or uuid.uuid4().hex
        if any(
            v["folder"] == folder and v["name"].casefold() == name.casefold() and k != key
            for k, v in self.types.items()
        ):
            raise ValueError("Deze blueprint bestaat al in dit posttype.")
        previous = self.types.get(key)
        capture = None
        if cmd.get("type_id"):
            if not previous or previous["folder"] != folder:
                raise ValueError("Blueprint niet gevonden in dit posttype.")
            if digest(previous) != cmd.get("revision_type"):
                raise ValueError("Deze blueprint is intussen gewijzigd. Vernieuw het overzicht.")
        elif cmd.get("post"):
            studio = Studio(self.owner, self.post(cmd["post"])["id"])
            draft = studio.draft_for(cmd["version"])
            if digest(draft) != cmd.get("snapshot"):
                raise ValueError("De montage is gewijzigd. Open de blueprint opnieuw.")
            capture = studio, draft, studio.library()
        bp = make_blueprint(cmd, previous, capture)
        with self.owner.write() as db:
            db.execute("""INSERT INTO blueprints(id,folder,name,design) VALUES (?,?,?,?)
                          ON CONFLICT(id) DO UPDATE SET name=excluded.name, design=excluded.design""",
                       (key, folder, name, encode(bp)))
            if not any(t["folder"] == folder for t in self.types.values()):
                db.execute("UPDATE post_types SET default_type=? WHERE id=?", (key, folder))
        return {"folder": folder, "type_id": key}

    def overview(self):
        # The planner needs compact metadata across dates. Large documents, prompts,
        # render histories and media are fetched separately for selected records.
        with self.owner.connect() as db:
            rows = db.execute("""SELECT id,folder,title,status,scheduled AS "when",planned_date,
                created,stage,type_id,type_name,settings,summary FROM posts
                WHERE deleted_at IS NULL ORDER BY created DESC""")
            posts = []
            for row in rows:
                post = dict(row)
                post.update(json.loads(post.pop("settings")))
                post.update(json.loads(post.pop("summary")))
                posts.append(post)
            deleted = [
                dict(r, expires_at=trash.expires_at(r["deleted_at"]))
                for r in db.execute("""SELECT id,title,folder,status,deleted_at FROM posts
                                       WHERE deleted_at IS NOT NULL ORDER BY deleted_at DESC""")
            ]
            calendar = {day: json.loads(entry) for day, entry in db.execute("SELECT day,entry FROM calendar")}
        return {
            "projects": self.projects, "project_id": self.id,
            "calendar_exceptions": calendar, "groups": list(self.groups.values()),
            "posts": posts, "trash": deleted,
            "types": [dict(materialize(bp), revision_type=digest(bp)) for bp in self.types.values()],
        }
