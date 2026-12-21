"""State and background actions for the Streamlit dashboard."""

import base64
import json
import re
import subprocess
import sys

from instarocket.diagnostics.log import Journal
from instarocket.faunamap.series import install_series
from instarocket.storage import OUTPUT, ROOT, digest, load, save
from instarocket.voice.demos import voice_options
from instarocket.voice.synthesis import script, speak

from .editor import (
    Studio,
    contact_image,
    production_names,
    soundtrack,
)
from .queueing import Jobs as SerialJobs
from .trash import TrashCleanup
from .workspace import Workspace, draft_info, workspace_path


def studio_jobs():
    space = Workspace(OUTPUT, production_names(), plans())
    live_posts = [key for key, post in space.posts.items() if not post.get("deleted_at")]
    jobs = Jobs(OUTPUT / "studio", live_posts=live_posts)
    with jobs.lock:
        install_series(space)
        jobs.cleanup = TrashCleanup(workspace_path(OUTPUT), jobs)
        jobs.cleanup.run()
    return jobs


def plans():
    if not OUTPUT.is_dir():
        return []
    return sorted(
        [
            p.name
            for p in OUTPUT.iterdir()
            if re.fullmatch(r"reel-\d{8}-\d{6}-\d{6}", p.name)
            and p.is_dir()
            and not p.is_symlink()
            and (p / "storyboard.json").exists()
            and (p / "project.json").exists()
            and not (p / "reel.mp4").exists()
        ],
        reverse=True,
    )


def plan_task(key, project, progress):
    from instarocket.generation.plan import storyboard

    root = OUTPUT / key
    if (
        root.is_symlink()
        or root.resolve().parent != OUTPUT.resolve()
        or (root / "storyboard.json").exists()
    ):
        raise ValueError("Deze post heeft al een storyboard of een ongeldig pad.")
    root.mkdir(parents=True, exist_ok=True)
    save(root / "project.json", project)
    log = Journal(root, project["model"])
    progress("Codex maakt een storyboard")
    storyboard(log, project["prompt"], project["duration"], project["mode"])
    return {"plan": root.name, "tokens": log.flush()["total_tokens"]}


def existing_shot(root, shot):
    """Mirror the production pipeline's resume checks without requesting new media."""
    assets = root / "assets"
    stem = f"{shot['id']:02}"
    if (assets / f"{stem}.png").is_file():
        return "AI-beeld"
    choices = assets / f"{stem}-choices.json"
    if shot["source"] == "web" and choices.is_file():
        photos = load(choices)
        if photos and all((assets / p["file"]).is_file() for p in photos):
            return "Webfoto’s"
    return ""


def plan_details(root):
    board = load(root / "storyboard.json")
    project = load(root / "project.json")
    edit_file = root / "edit.json"
    lines = []
    if project.get("voice") and edit_file.is_file():
        lines = [row.get("narration", "") for row in load(edit_file)["scenes"]]
    return {
        "narration": lines,
        "name": root.name,
        "title": board["title"],
        "scenes": [s | {"existing": existing_shot(root, s)} for s in board["scenes"]],
        "extra": project.get("max_extra_ai", 2),
        "width": project.get("width", 1080),
        "height": project.get("height", 1920),
        "duration": project.get("duration", 30),
        "voice": project.get("voice", ""),
        "type_name": (project.get("blueprint") or {}).get("name", ""),
    }


def build_task(cmd, progress):
    if cmd.get("plan") not in plans():
        raise ValueError("Storyboard niet beschikbaar.")
    root = OUTPUT / cmd["plan"]
    if type(cmd["extra"]) is not int or not 0 <= cmd["extra"] <= 16:
        raise ValueError("Kies een limiet van 0 tot en met 16 extra AI-beelden.")
    board = load(root / "storyboard.json")
    if cmd.get("narration"):
        # A first render may have stopped on a sentence that is too long.
        # Repair it without repeating the storyboard, image or copy requests.
        edit_file = root / "edit.json"
        edit = load(edit_file)
        for row, line in zip(edit["scenes"], cmd["narration"], strict=True):
            if not isinstance(line, str) or len(line) > 400:
                raise ValueError("Gebruik maximaal 400 tekens per scène.")
            row["narration"] = line.strip()
        save(edit_file, edit)
    for row, text in zip(board["scenes"], cmd["descriptions"], strict=True):
        if existing_shot(root, row):
            continue
        if not text.strip() or len(text) > 32000:
            raise ValueError("Vul alle beeldomschrijvingen in.")
        row["image_prompt" if row["source"] == "ai" else "query"] = text
    save(root / "storyboard.json", board)
    progress("Productie hervatten")
    with subprocess.Popen(
        [
            sys.executable,
            "-u",
            str(ROOT / "main.py"),
            "--resume",
            str(root),
            "--max-extra-ai",
            str(cmd["extra"]),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ) as run:
        error = ""
        for line in run.stdout:
            if line.startswith("["):
                progress(line.strip())
            if line.startswith("Fout:"):
                error = line.strip()
        if run.wait():
            raise ValueError(error or "Productie gestopt. Open het storyboard om te hervatten.")
    return {"project": root.name}


def run_job(cmd, progress):
    """Run only the immutable settings submitted for this post, independent of the active tab."""
    action = cmd["action"]
    key = cmd["project"]
    if action in ("plan", "produce"):
        project = cmd["settings"]
        result = plan_task(key, project, progress)
        if action == "plan":
            return result
        board = load(OUTPUT / key / "storyboard.json")
        return build_task(
            {
                "plan": key,
                "descriptions": [
                    s.get("image_prompt" if s["source"] == "ai" else "query", "")
                    for s in board["scenes"]
                ],
                "extra": project["max_extra_ai"],
            },
            progress,
        )
    if action == "build":
        return build_task(cmd, progress)
    studio = Studio(key)
    if action == "revise":
        from .revisions import revise

        return revise(studio, cmd["version"], cmd["prompt"], progress, snapshot=cmd.get("draft"))
    if action == "render":
        return studio.render_copy(cmd["draft"], progress)
    if action == "script":
        return script(
            studio, cmd["draft"], cmd.get("direction", ""), progress, cmd.get("again", False)
        )
    if action in ("image", "search", "text"):
        return studio.material(
            action, cmd["uid"], cmd["prompt"], progress, again=cmd.get("again", False)
        )
    raise ValueError("Onbekende taak.")


class Jobs(SerialJobs):
    def __init__(self, path=None, *, live_posts=None):
        super().__init__(path=path, runner=run_job, live_posts=live_posts)
        self.cleanup = None


def command(cmd, jobs):
    action = cmd["action"]
    if action in ("poll", "refresh", "queue_scope"):
        return {}
    if action == "listen":
        wav = speak(cmd["voice"], cmd["text"])
        return {
            "wav": "data:audio/wav;base64," + base64.b64encode(wav.read_bytes()).decode("ascii")
        }
    with jobs.lock:
        if jobs.cleanup:
            jobs.cleanup.check_due()
        space = Workspace(OUTPUT, production_names(), plans())
        if action in ("trash_post", "restore_post"):
            project_id = space.project(cmd.get("project_id"))
            restore = action == "restore_post"
            post = space.post(cmd.get("post"), project_id, trashed=restore)
            if restore:
                result = space.set_trashed(post, False)
            else:
                with jobs.removing_post(post["id"]):
                    result = space.set_trashed(post, True)
            if jobs.cleanup:
                jobs.cleanup.schedule(space.posts)
            return result
        pid = space.project(cmd.get("project_id", space.default_project))
        cmd = {**cmd, "project_id": pid}
        if action == "home":
            return {"project_id": space.default_project}
        if action == "switch_project":
            return {"project_id": space.project(cmd.get("target_project"))}
        if action == "project_name" and cmd.get("target_project") and cmd["target_project"] != pid:
            raise ValueError("Wissel eerst naar het project dat je wilt hernoemen.")
        if action == "group_name" and cmd.get("folder") and cmd.get("destination", pid) != pid:
            folder = space.folder(cmd["folder"], pid)
            if any(p["folder"] == folder and jobs.busy(post=k) for k, p in space.posts.items()):
                raise ValueError("Verplaats dit posttype zodra de bijbehorende taken klaar zijn.")
        if action in ("group_name", "weekday", "project_name", "calendar_exception"):
            return getattr(space, action)(cmd)
        if action in (
            "plan",
            "produce",
            "revise",
            "build",
            "render",
            "image",
            "script",
            "search",
            "text",
        ) and jobs.get(cmd["id"]):
            return {}
        if action in ("metadata", "idea", "plan", "produce"):
            if cmd.get("post"):
                post = space.post(cmd["post"], pid)
                if (action != "metadata" or post["folder"] != cmd.get("folder")) and jobs.busy(
                    post=post["id"]
                ):
                    raise ValueError(
                        "Deze post staat al in de wachtrij. Maak een variant voor een nieuwe opdracht."
                    )
            if action == "metadata":
                return space.metadata(cmd)
            if (
                action == "produce"
                and "extra" in cmd
                and (type(cmd["extra"]) is not int or not 0 <= cmd["extra"] <= 16)
            ):
                raise ValueError("Kies een limiet van 0 tot en met 16 extra AI-beelden.")
            result = space.idea(cmd)
            if action == "idea":
                return result
            key = result["post"]
            settings = space.plan_input(key, pid)
            if action == "produce" and "extra" in cmd:
                settings["max_extra_ai"] = cmd["extra"]
            jobs.launch(
                {
                    "id": cmd["id"],
                    "action": action,
                    "project_id": pid,
                    "project": key,
                    "title": space.posts[key]["title"],
                    "settings": settings,
                }
            )
            return result
        if action == "blueprint":
            space.folder(cmd.get("folder"), pid)
            if "draft" in cmd:
                space.post(cmd["post"], pid)
                Studio(cmd["post"]).store(cmd["draft"], cmd["revision"])
                if cmd.get("version") == "draft":
                    cmd["snapshot"] = digest(cmd["draft"])
            return space.blueprint(cmd)
        if action == "open" and not cmd["project"]:
            return {}
        key = cmd["plan"] if action == "build" else cmd["project"]
        post = space.post(key, pid)
        if action == "build":
            if jobs.busy(post=key) or space.stage(key) != "plan":
                raise ValueError("Dit storyboard is al in productie of niet beschikbaar.")
            jobs.launch({**cmd, "project": key, "title": post["title"]})
            return {}
        studio = Studio(key)
        if action == "video":
            studio.version(cmd["version"])
            return {}
        if action == "open":
            return {}
        if action == "final":
            return {"post": key, **studio.set_final(cmd["version"])}
        if action == "load_version":
            return {"selected_draft": studio.draft_for(cmd["version"])}
        if action == "revise":
            prompt = cmd.get("prompt", "").strip()
            if not prompt or len(prompt) > 32000:
                raise ValueError("Beschrijf je wijziging in maximaal 32.000 tekens.")
            if jobs.busy(post=key):
                raise ValueError("Er loopt al een opdracht voor deze post.")
            version = cmd["version"]
            task = {
                "action": action,
                "id": cmd["id"],
                "project_id": pid,
                "project": key,
                "title": post["title"],
                "version": version,
                "prompt": prompt,
            }
            if version == "draft":
                if "draft" in cmd:
                    studio.store(cmd["draft"], cmd["revision"])
                task["draft"] = studio.draft()
            else:
                studio.version(version)
            jobs.launch(task)
            return {"post": key}
        if action not in ("save", "render", "script", "image", "search", "text", "upload"):
            raise ValueError("Onbekende actie")
        if action != "save" and jobs.busy(post=key):
            raise ValueError("Voor deze post staat nog een taak in de wachtrij.")
        if "draft" in cmd:
            studio.store(cmd["draft"], cmd["revision"])
        if action == "upload":
            return {"files": [studio.upload(cmd["uid"], cmd["bytes"])], "uid": cmd["uid"]}
        if action != "save":
            jobs.launch({**cmd, "title": post["title"]})
    return {}


def usage(studio):
    rows = []
    for source in [
        studio.original,
        *sorted((studio.base / "tasks").glob("*")),
        *sorted((studio.base / "renders").glob("*")),
    ]:
        path = source / "debug" / "usage.json"
        if not path.exists():
            continue
        data = load(path)
        events = {}
        log = source / "debug" / "timeline.jsonl"
        if log.exists():
            for line in log.read_text(encoding="utf-8").splitlines():
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if e["event"] in {"prompt", "response", "error"}:
                    events.setdefault(e["step"], []).append(
                        {
                            "time": e["time"],
                            "kind": e["event"],
                            "text": e.get("text", e.get("message", "")),
                        }
                    )
        for s in data["steps"]:
            rows.append(
                {**s, "events": events.get(s["id"], []), "origin": source == studio.original}
            )
    return sorted(rows, key=lambda s: s["start"])


def payload(
    active, jobs, *, poll=False, project_id=None, global_queue=False, job_id=None, previous=None
):
    with jobs.lock:
        if jobs.cleanup:
            jobs.cleanup.check_due()
        if poll and project_id is None and not job_id and previous is None:
            status = jobs.status
            if status.get("running") and not status.get("project_id"):
                return {"delta": True, "job": status}
        if project_id is None:
            project_id = Workspace(OUTPUT, production_names(), plans()).default_project
        rows = jobs.items(None if global_queue else project_id)
        # A tab can receive editing suggestions only for its own most recent request.
        status = jobs.get(job_id) if job_id else {}
        if status.get("project_id") != project_id or status.get("project") != active:
            status = {}
        running = [r for r in rows if r["state"] in ("pending", "running")]
        # A different tab can trash or restore a post without changing the queue.
        file = workspace_path(OUTPUT)
        tick = [
            len(rows),
            len(running),
            rows[0]["id"] if rows else None,
            next((r["id"] for r in running if r["state"] == "running"), None),
            file.stat().st_mtime_ns if file.exists() else None,
        ]
        info = {
            "job": status,
            "queue": rows,
            "global_queue": global_queue,
            "tick": tick,
        }
        if poll and previous == tick and (not status or status["running"]):
            return {"delta": True, **info}
        names = production_names()
        pending = plans()
        space = Workspace(OUTPUT, names, pending)
        overview = space.overview(project_id)
        allowed = {post["id"] for post in overview["posts"]}
        if active and active not in allowed:
            info["job"] = {}
        names = [name for name in names if name in allowed]
        busy_posts = {r["project"] for r in running}
        pending = [name for name in pending if name in allowed and name not in busy_posts]
        selected = active if active in names else ""
    if not selected:
        for post in overview["posts"]:
            if post["stage"] == "ready":
                studio = Studio(post["id"])
                library = studio.library()
                photos = []
                post["history"] = {}
                for v in post["versions"]:
                    if v != "original":
                        ready = load(studio.version(v) / "ready.json")
                        post["history"][v] = {
                            "prompt": ready.get("prompt", ""),
                            "base_version": ready.get("base_version", ""),
                        }
                rendered = studio.draft_for(post["version"])
                for s in rendered["scenes"][:3]:
                    try:
                        photos.append(
                            contact_image(studio.source(s["file"], library[s["file"]]), small=True)
                        )
                    except (KeyError, ValueError, OSError):
                        continue
                if post["format"]:
                    cover = studio.version(post["version"]) / "cover.jpg"
                    if cover.is_file():
                        photos = [contact_image(cover, small=True)]
                post["photos"] = photos
    data = {
        "projects": names,
        "project": selected,
        "voices": voice_options(),
        **info,
        "plans": [plan_details(OUTPUT / name) for name in pending],
        "workspace": overview,
    }
    if not selected:
        return data
    studio = Studio(selected)
    draft = studio.draft()
    library = studio.library()
    for filename, info in library.items():
        try:
            info["src"] = contact_image(studio.source(filename, info))
        except (ValueError, OSError):
            info["src"] = ""
    if studio.format:
        from .proofs import proofs

        data["proofs"] = proofs(studio, draft, library)
    movie = studio.original / "reel.mp4"
    matching = False
    snapshots = {}
    for version in studio.versions():
        saved = load(studio.version(version) / "draft.json")
        if not matching and saved == draft:
            movie = studio.version(version) / "reel.mp4"
            matching = True
        ready = load(studio.version(version) / "ready.json")
        snapshots[version] = {
            "prompt": ready.get("prompt", ""),
            "base_version": ready.get("base_version", ""),
            "scenes": draft_info(saved),
            "snapshot": digest(saved),
            "voice": saved.get("voice", ""),
        }
    data.update(
        draft=draft,
        defaults=studio.defaults(),
        revision=digest(draft),
        library=library,
        audio=soundtrack(str(movie), movie.stat().st_mtime_ns),
        title=studio.board["title"],
        shots=studio.board["scenes"],
        settings=studio.project,
        versions=studio.versions(),
        final=studio.final_version(),
        snapshots=snapshots,
        usage=usage(studio),
    )
    return data
