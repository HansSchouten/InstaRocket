"""Local organisation of posts. Media directories keep their stable production ids."""

import json
import re
import uuid
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import UTC, datetime

from instarocket.rendering.video import FPS, validate_dimensions
from instarocket.storage import digest, load, save, stamp
from instarocket.voice.catalog import DEFAULT_PIPER
from instarocket.voice.synthesis import check_voice

from . import planner, trash
from .editor import Studio

STATUSES = ("concept", "ingepland", "geplaatst")
INITIAL_PROJECTS = {
    "falcotravel": "FalcoTravel",
    "faunamap": "FaunaMap",
    "landrivals": "LandRivals",
}
GROUP_DEFAULTS = {
    "width": 1080,
    "height": 1920,
    "duration": 30,
    "mode": "hybrid",
    "voice": DEFAULT_PIPER,
}


def workspace_path(output):
    return output / "studio" / "workspace.json"


def new_group(key, project_id, name):
    return {
        "id": key,
        "project_id": project_id,
        "name": name,
        "days": [],
        "default_type": "",
        "defaults": GROUP_DEFAULTS.copy(),
    }


def migrate(data):
    """Keep the original folder ids and production ids. Only ownership changes."""
    groups = {key: new_group(key, "falcotravel", name) for key, name in data["projects"].items()}
    if not groups and (data["posts"] or data["types"]):
        groups["first"] = new_group("first", "falcotravel", "Algemeen")
    first = next(iter(groups), None)
    usage = defaultdict(Counter)
    for post in data["posts"].values():
        if post.get("folder") not in groups:
            post["folder"] = first
        key = (post.get("blueprint") or {}).get("id")
        if key in data["types"]:
            usage[key][post["folder"]] += 1

    # A reusable blueprint can be based on a post in a different group.
    # Prefer the group that has actually used it, then the source post's group.
    for key, bp in data["types"].items():
        source = data["posts"].get(bp.get("source_post"), {})
        folder = max(usage[key], key=usage[key].get, default=source.get("folder", first))
        bp["folder"] = folder
        current = groups[folder]["default_type"]
        if not current or usage[key][folder] > usage[current][folder]:
            groups[folder]["default_type"] = key
    data.update(version=2, projects=INITIAL_PROJECTS.copy(), groups=groups)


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


def settings(data, count=0):
    width, height = validate_dimensions(data.get("width", 1080), data.get("height", 1920))
    duration = data["duration"]
    minimum = max(12, 2 * count)
    if type(duration) is not int or not minimum <= duration <= 60:
        raise ValueError(
            f"Kies een duur van {minimum} tot 60 hele seconden. Elke scène duurt minimaal twee seconden."
        )
    return {
        "duration": duration,
        "width": width,
        "height": height,
        "voice": check_voice(data.get("voice", "")),
    }


def post_settings(data):
    if data["mode"] not in ("web", "hybrid", "ai"):
        raise ValueError("Onbekende beeldbron.")
    return settings(data) | {"mode": data["mode"]}


def resize_timing(weights, seconds):
    """Proportional allocation with a two-second floor and exact rounded cut times."""
    remaining = seconds * FPS
    pending = dict(enumerate(weights))
    result = [0] * len(weights)
    while pending:
        total = sum(pending.values())
        short = [i for i, n in pending.items() if n * remaining < 60 * total]
        if not short:
            cut = 0
            elapsed = 0
            for i, n in pending.items():
                elapsed += n
                nxt = round(elapsed * remaining / total)
                result[i] = nxt - cut
                cut = nxt
            break
        for i in short:
            result[i] = 60
            remaining -= 60
            del pending[i]
    return result


def selection(studio, version):
    if version == "draft":
        return studio.draft()
    if version == "original":
        return studio.defaults()
    return load(studio.version(version) / "draft.json")


def draft_info(draft):
    return [
        {"title": s["title"], "frames": s["frames"], "motion": s["motion"]} for s in draft["scenes"]
    ]


class Workspace:
    """All updates are serialized by the dashboard job lock and saved atomically."""

    def __init__(self, output, ready, plans):
        self.output = output
        self.ready = set(ready)
        self.plans = set(plans)
        self.file = workspace_path(output)
        changed = not self.file.exists()
        if not changed:
            raw = self.file.read_bytes()
            self.data = json.loads(raw)
            version = self.data.get("version", 1)
            if version == 1:
                # Preserve the exact bytes (including encoding and line endings) once.
                backup = self.file.with_name("workspace.v1.json")
                if not backup.is_file():
                    with backup.open("xb") as stream:
                        stream.write(raw)
                migrate(self.data)
                changed = True
            elif version != 2:
                raise ValueError("Deze versie van de werkruimte wordt niet ondersteund.")
        else:
            self.data = {
                "version": 2,
                "projects": INITIAL_PROJECTS.copy(),
                "groups": {},
                "posts": {},
                "types": {},
            }
        self.projects = self.data["projects"]
        self.default_project = next(iter(self.projects))
        self.groups = self.data["groups"]
        for group in self.groups.values():
            group["defaults"] = GROUP_DEFAULTS | group.get("defaults", {})
        self.posts = self.data["posts"]
        self.types = self.data["types"]
        for name in [*ready, *plans]:
            if name in self.posts:
                continue
            root = output / name
            cfg = load(root / "project.json")
            board = load(root / "storyboard.json")
            title = board.get("title", name)
            if name in self.ready:
                first = load(root / "montage.json")[0]
                title = first.get("title") or title
            folder = cfg.get("folder")
            if folder not in self.groups:
                folder = self._import_group()
            self.posts[name] = {
                "id": name,
                "title": title,
                "folder": folder,
                "status": "concept",
                "when": "",
                "planned_date": "",
                "prompt": cfg.get("prompt", ""),
                "mode": cfg.get("mode", "hybrid"),
                "blueprint": cfg.get("blueprint"),
                "created": name,
                **settings({"duration": 30, **cfg}),
            }
            changed = True
        if changed:
            self.commit()

    def _import_group(self):
        for key, group in self.groups.items():
            if group["project_id"] == self.default_project:
                return key
        key = "first" if "first" not in self.groups else uuid.uuid4().hex
        self.groups[key] = new_group(key, self.default_project, "Algemeen")
        return key

    def commit(self):
        self.file.parent.mkdir(parents=True, exist_ok=True)
        save(self.file, self.data)

    def stage(self, key):
        if key in self.ready:
            return "ready"
        if key in self.plans:
            return "plan"
        return "idea"

    def project(self, key):
        if not isinstance(key, str) or key not in self.projects:
            raise ValueError("Kies een bestaand project.")
        return key

    def folder(self, key, project_id=None):
        if not isinstance(key, str) or key not in self.groups:
            raise ValueError("Kies een bestaand posttype.")
        if project_id is not None and self.groups[key]["project_id"] != project_id:
            raise ValueError("Kies een posttype binnen dit project.")
        return key

    def post(self, key, project_id=None, *, trashed=False):
        if not isinstance(key, str) or key not in self.posts:
            raise ValueError("Post niet gevonden.")
        post = self.posts[key]
        self.folder(post["folder"], project_id)
        if bool(post.get("deleted_at")) != trashed:
            if trashed:
                raise ValueError("Deze post staat niet meer in de prullenbak.")
            raise ValueError("Deze post staat in de prullenbak. Herstel de post om door te gaan.")
        return post

    def set_trashed(self, post, trashed):
        # Keep the original id registered so discovery never reimports the media directory.
        if trashed:
            post["trash_targets"] = trash.media_ids(self.output, post["id"])
            post["deleted_at"] = datetime.now(UTC).isoformat(timespec="microseconds")
        else:
            if trash.expired(post["deleted_at"]):
                raise ValueError("De hersteltermijn van zeven dagen is verstreken.")
            post.pop("trash_targets", None)
            del post["deleted_at"]
        self.commit()
        return {"post": post["id"]}

    def project_name(self, cmd):
        key = self.project(cmd["target_project"]) if cmd.get("target_project") else uuid.uuid4().hex
        name = label(cmd["name"])
        if any(v.casefold() == name.casefold() and k != key for k, v in self.projects.items()):
            raise ValueError("Er bestaat al een project met die naam.")
        self.projects[key] = name
        self.commit()
        return {"project_id": key}

    def group_name(self, cmd):
        source = self.project(cmd.get("project_id"))
        destination = self.project(cmd.get("destination") or source)
        key = self.folder(cmd["folder"], source) if cmd.get("folder") else uuid.uuid4().hex
        previous = self.groups.get(key, {})
        name = label(cmd["name"])
        if any(
            group["project_id"] == destination
            and group["name"].casefold() == name.casefold()
            and key != other
            for other, group in self.groups.items()
        ):
            raise ValueError("Dit posttype bestaat al in het doelproject.")
        default = cmd.get("default_type", previous.get("default_type", ""))
        if not isinstance(default, str) or (
            default and self.types.get(default, {}).get("folder") != key
        ):
            raise ValueError("Kies een blueprint van dit posttype.")
        days = weekdays(cmd.get("days", previous.get("days", [])))
        defaults = cmd.get("defaults", {})
        if not isinstance(defaults, dict) or not defaults.keys() <= GROUP_DEFAULTS.keys():
            raise ValueError("Ongeldige voorkeuren voor dit posttype.")
        preferences = post_settings(previous.get("defaults", GROUP_DEFAULTS) | defaults)
        if destination != source:
            planner.detach_folder(self._exceptions(source), key)
        # Post and blueprint records point at the stable group id, so this single
        # change moves them together without relocating media or editing snapshots.
        self.groups[key] = new_group(key, destination, name) | {
            "days": days,
            "default_type": default,
            "defaults": preferences,
        }
        self.commit()
        return {"project_id": destination, "folder": key}

    def weekday(self, cmd):
        project_id = self.project(cmd.get("project_id"))
        day = weekdays([cmd.get("day")])[0]
        folders = cmd.get("folders")
        if not isinstance(folders, list) or not all(isinstance(key, str) for key in folders):
            raise ValueError("Kies de posttypes voor deze dag.")
        selected = {self.folder(key, project_id) for key in folders}
        for key, group in self.groups.items():
            if group["project_id"] == project_id:
                days = set(group["days"])
                if key in selected:
                    days.add(day)
                else:
                    days.discard(day)
                group["days"] = sorted(days)
        self.commit()
        return {"day": day}

    def _exceptions(self, project_id):
        return self.data.get("calendar_exceptions", {}).get(project_id, {})

    def calendar_exception(self, cmd):
        project_id = self.project(cmd.get("project_id"))
        day, entry = planner.parse_exception(cmd, lambda key: self.folder(key, project_id))
        exceptions = self._exceptions(project_id)
        if entry != exceptions.get(day):
            if entry is None:
                del exceptions[day]
            else:
                exceptions[day] = entry
            self.data.setdefault("calendar_exceptions", {})[project_id] = exceptions
            self.commit()
        return {"date": day}

    def metadata(self, cmd):
        project_id = self.project(cmd.get("project_id"))
        post = self.post(cmd["post"], project_id)
        status = cmd["status"]
        if status not in STATUSES:
            raise ValueError("Ongeldige status.")
        when = cmd.get("when", "") if status != "concept" else ""
        if when:
            try:
                when = datetime.strptime(when, "%Y-%m-%dT%H:%M").isoformat(timespec="minutes")
            except (TypeError, ValueError) as exc:
                raise ValueError("Kies een geldige datum en tijd.") from exc
        post.update(
            status=status,
            when=when,
            planned_date=planner.concept_date(cmd, post, status),
            folder=self.folder(cmd.get("folder"), project_id),
            title=label(cmd["title"], 120),
        )
        self.commit()
        return {"post": post["id"], "folder": post["folder"]}

    def idea(self, cmd):
        """Keep ideas free of generation and give every variant its own snapshots and renders."""
        project_id = self.project(cmd.get("project_id"))
        folder = self.folder(cmd.get("folder"), project_id)
        key = cmd.get("post") or "reel-" + stamp()
        if cmd.get("post"):
            current = self.post(key, project_id)
            if self.stage(key) != "idea" or not re.fullmatch(r"reel-\d{8}-\d{6}-\d{6}", key):
                raise ValueError("Deze post heeft al een storyboard. Maak een variant.")
        else:
            current = {"id": key, "status": "concept", "when": "", "created": stamp()}
        prompt = cmd["prompt"].strip() if isinstance(cmd.get("prompt"), str) else ""
        type_id = cmd.get("type_id", "")
        bp = None
        if type_id:
            previous = current.get("blueprint") or {}
            if type_id == previous.get("id"):
                bp = previous
            else:
                bp = self.types.get(type_id)
                if not bp or bp["folder"] != folder:
                    raise ValueError("Kies een blueprint van dit posttype.")
        if not prompt and bp and bp.get("format") == "photo-of-the-week":
            prompt = "Kies de mooiste communityfoto van de afgelopen zeven dagen."
        if not prompt or len(prompt) > 32000:
            raise ValueError("Geef een onderwerp van 1 tot 32.000 tekens op.")
        spec = post_settings(bp or (self.groups[folder]["defaults"] | cmd))
        self.posts[key] = {
            **current,
            **spec,
            "folder": folder,
            "planned_date": planner.concept_date(cmd, current, current["status"]),
            "title": label(cmd.get("title", "").strip() or prompt.splitlines()[0][:80], 120),
            "prompt": prompt,
            "blueprint": deepcopy(bp),
        }
        self.commit()
        return {"post": key, "folder": self.posts[key]["folder"]}

    def plan_input(self, key, project_id=None):
        post = self.post(key, project_id)
        if self.stage(key) != "idea" or not re.fullmatch(r"reel-\d{8}-\d{6}-\d{6}", key):
            raise ValueError("Open het bestaande storyboard om verder te gaan.")
        bp = post.get("blueprint") or {}
        spec = {
            **settings(post),
            "prompt": post["prompt"],
            "mode": post["mode"],
            "model": "gpt-6.3-astra",
            "max_extra_ai": bp.get("max_extra_ai", 2),
            "music": bp.get("music"),
            "blueprint": deepcopy(bp) or None,
            "folder": post["folder"],
        }
        return spec

    def blueprint(self, cmd):
        from .blueprint import make_blueprint

        project_id = self.project(cmd.get("project_id"))
        folder = self.folder(cmd.get("folder"), project_id)
        name = label(cmd["name"])
        key = cmd.get("type_id") or uuid.uuid4().hex
        if any(
            v["folder"] == folder and v["name"].casefold() == name.casefold() and k != key
            for k, v in self.types.items()
        ):
            raise ValueError("Deze blueprint bestaat al in dit posttype.")
        if cmd.get("type_id"):
            if key not in self.types or self.types[key]["folder"] != folder:
                raise ValueError("Blueprint niet gevonden in dit posttype.")
            bp = deepcopy(self.types[key])
            if digest(bp) != cmd.get("revision_type"):
                raise ValueError("Deze blueprint is intussen gewijzigd. Vernieuw het overzicht.")
            bp["name"] = name
            bp["instructions"] = cmd["instructions"].strip()
            if len(bp["instructions"]) > 32000:
                raise ValueError("Gebruik maximaal 32.000 tekens voor de stijlinstructies.")
            for scene, role in zip(bp["scenes"], cmd["roles"], strict=True):
                scene["role"] = label(role, 160)
        else:
            source = self.post(cmd["post"], project_id)
            studio = Studio(source["id"])
            version = cmd.get("version", "draft")
            draft = selection(studio, version)
            if cmd.get("snapshot") and digest(draft) != cmd["snapshot"]:
                raise ValueError("De montage is gewijzigd. Open de blueprint opnieuw.")
            bp = make_blueprint(studio, draft, name, cmd["instructions"], cmd["roles"])
            bp.update(
                id=key,
                folder=folder,
                source_post=source["id"],
                source_version=version,
                created=stamp(),
                weights=[s["frames"] for s in bp["scenes"]],
            )
        bp.update(settings(cmd, len(bp["scenes"])))
        for s, frames in zip(
            bp["scenes"], resize_timing(bp["weights"], bp["duration"]), strict=True
        ):
            s["frames"] = frames
        if not any(t["folder"] == folder for t in self.types.values()):
            self.groups[folder]["default_type"] = key
        self.types[key] = bp
        self.commit()
        return {"folder": folder, "type_id": key}

    def overview(self, project_id=None):
        project_id = self.default_project if project_id is None else self.project(project_id)
        groups = {k: g for k, g in self.groups.items() if g["project_id"] == project_id}
        posts = []
        trashed_posts = []
        for key, row in reversed(self.posts.items()):
            if row["folder"] not in groups:
                continue
            if row.get("deleted_at"):
                item = {k: row[k] for k in ("id", "title", "folder", "status", "deleted_at")}
                item["expires_at"] = trash.expires_at(row["deleted_at"])
                trashed_posts.append(item)
                continue
            post = row.copy()
            bp = post.pop("blueprint") or {}
            post.update(
                planned_date=row.get("planned_date", ""),
                type_id=bp.get("id", ""),
                type_name=bp.get("name", ""),
                stage=self.stage(key),
                format=bp.get("format", ""),
                max_extra_ai=bp.get("max_extra_ai", 2),
            )
            if key in self.ready:
                studio = Studio(key)
                draft = studio.draft()
                versions = studio.versions()
                final = studio.final_version()
                post.update(
                    count=len(draft["scenes"]),
                    version=final or (versions[0] if versions else "original"),
                    final=final,
                    versions=[*versions, "original"],
                    voice=draft.get("voice", post["voice"]),
                )
            posts.append(post)
        types = []
        for bp in reversed(self.types.values()):
            if bp["folder"] not in groups:
                continue
            view = {k: v for k, v in bp.items() if k not in ("weights", "music")}
            view["revision_type"] = digest(bp)
            types.append(view)
        return {
            "projects": self.projects,
            "project_id": project_id,
            "calendar_exceptions": self._exceptions(project_id),
            "groups": list(groups.values()),
            "posts": posts,
            "trash": sorted(trashed_posts, key=lambda row: row["deleted_at"], reverse=True),
            "types": types,
        }
