"""Studio commands, lightweight project overviews and production jobs."""
import base64
import json
import os
import subprocess
import sys

from instarocket.diagnostics.log import EVENT_PREFIX, Journal, event_sink
from instarocket.generation import music
from instarocket.projects import project
from instarocket.storage import ROOT, digest, load, save, stamp
from instarocket.voice.demos import voice_options
from instarocket.voice.synthesis import script, speak

from . import live, timeline
from .blueprint import make_blueprint, music_settings, text
from .audio_preview import preview
from .editor import BASE_FILES, Studio, contact_image
from .queueing import Jobs
from .storyboards import plan_details, save_plan
from .trash import TrashCleanup
from .workspace import DEFAULT_MODEL, Workspace, draft_info, refresh_post

LAZY_ACTIONS = {"post_covers", "post_details", "open_plan", "job_log"}


def studio_jobs():
    jobs = Jobs(run_job)
    jobs.cleanup = TrashCleanup(jobs)
    jobs.cleanup.run()
    return jobs


def design_task(owner, cmd, progress):
    root = owner.root / "blueprints" / "designs" / stamp()
    root.mkdir(parents=True)
    log = Journal(root, cmd["model"])
    if cmd["action"] == "redesign":
        from instarocket.generation.redesign import redesign

        progress("Codex werkt de wijzigingen uit")
        changes = redesign(log, **cmd["settings"])
        result = {
            **changes,
            "original": cmd["settings"]["blueprint"],
            "brief": cmd["settings"]["brief"],
            "focus": cmd["settings"]["focus"],
            "blueprint_id": cmd["blueprint_id"],
            "blueprint_revision": cmd["blueprint_revision"],
        }
    else:
        from instarocket.generation.design import design

        progress("Codex ontwerpt de blueprint")
        result = {"proposal": design(log, **cmd["settings"])}
    result["proposal"]["post_type_id"] = cmd["post_type_id"]
    usage = log.flush()
    return {
        **result,
        "tokens": None if usage["unknown_steps"] else usage["total_tokens"],
        "estimated_usd": usage["estimated_usd"],
    }



def plan_task(root, settings, progress):
    from instarocket.generation.plan import storyboard

    if (root / "storyboard.json").exists():
        raise ValueError("Deze post heeft al een storyboard.")
    root.mkdir(parents=True, exist_ok=True)
    save(root / "project.json", settings)
    log = Journal(root, settings["model"])
    progress("Storyboard wordt gemaakt")
    storyboard(log, settings["prompt"], settings["duration"], settings["mode"])
    return {"plan": root.name, "tokens": log.flush()["total_tokens"]}


def build_task(root, progress):
    if not (root / "storyboard.json").is_file() or all((root / f).is_file() for f in BASE_FILES):
        raise ValueError("Storyboard niet beschikbaar.")
    progress("Productie hervatten")
    with subprocess.Popen(
        [sys.executable, "-u", str(ROOT / "main.py"), "--resume", str(root)],
        env={**os.environ, "INSTAROCKET_WORKER": "1"},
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
            if line.startswith(EVENT_PREFIX):
                if sink := event_sink.get():
                    sink(json.loads(line.removeprefix(EVENT_PREFIX)))
            if line.startswith("Fout:"):
                error = line.strip()
        if run.wait():
            raise ValueError(error or "Productie gestopt. Open het storyboard om te hervatten.")
    return {"project": root.name}


def run_job(cmd, progress):
    """Resolve the owning project from its stable id, independent of the current UI."""
    owner = project(cmd["project_id"])
    action = cmd["action"]
    if action in ("design", "redesign"):
        return design_task(owner, cmd, progress)
    key = cmd["project"]
    with owner.connect() as db:
        if not db.execute("SELECT 1 FROM posts WHERE id=? AND deleted_at IS NULL", (key,)).fetchone():
            raise ValueError("De post is niet beschikbaar.")
    root = owner.post_path(key)
    try:
        if action in ("plan", "produce"):
            result = plan_task(root, cmd["settings"], progress)
            if action == "plan":
                return result
            # Publish the storyboard before the media worker starts.
            refresh_post(owner, key)
        if action in ("produce", "build"):
            return build_task(root, progress)
        studio = Studio(owner, key)
        if action == "fragment":
            return timeline.edit(studio, cmd, progress)
        if action == "revoice":
            from .revoice import render_voice

            return render_voice(studio, cmd["version"], cmd["voice"])
        if action == "revise":
            from .revisions import revise

            return revise(studio, cmd["version"], cmd["prompt"], progress,
                          snapshot=cmd.get("draft"), render_id=cmd.get("preview_id"))
        if action == "render":
            return studio.render_copy(cmd["draft"], progress, render_id=cmd.get("preview_id"))
        if action == "script":
            return script(studio, cmd["draft"], cmd.get("direction", ""), progress, cmd.get("again", False))
        if action in ("image", "search"):
            return studio.material(action, cmd["uid"], cmd["prompt"], progress,
                                   again=cmd.get("again", False), kind=cmd.get("media_kind", "photo"))
        raise ValueError("Onbekende taak.")
    finally:
        if action in ("plan", "produce", "build", "revise", "render", "revoice", "fragment"):
            refresh_post(owner, key)


def command(cmd, jobs):
    action = cmd["action"]
    if action in ("poll", "refresh", "queue_scope", "older_jobs"):
        return {}
    space = Workspace(cmd.get("project_id"))
    pid, owner = space.id, space.owner
    cmd = {**cmd, "project_id": pid}
    if action == "listen":
        key = space.post(cmd["project"])["id"]
        wav = speak(cmd["voice"], cmd["text"], cache=owner.post_path(key) / "voiceovers")
        return {"wav": "data:audio/wav;base64," + base64.b64encode(wav.read_bytes()).decode("ascii")}
    if action == "post_covers":
        return {"covers": space.covers(cmd["posts"])}
    if action == "job_log":
        return {"log": jobs.log(cmd["owner_id"], cmd["job_id"], cmd.get("after", 0), cmd.get("before", 0))}
    if action == "post_details":
        return {"details": space.details(cmd["post"])}
    if action == "open_plan":
        post = space.post(cmd["post"])
        root = owner.post_path(post["id"])
        if not (root / "storyboard.json").is_file():
            raise ValueError("Het storyboard is nog niet klaar.")
        read_only = post["stage"] != "plan" or jobs.busy(post=post["id"], project_id=pid)
        return {"storyboard": plan_details(root) | {"read_only": read_only}}
    with jobs.lock:
        jobs.cleanup.check_due()
        if action == "upload_music":
            return {"track": music.upload(owner, cmd["name"], cmd["bytes"])}
        if action in ("trash_post", "restore_post"):
            result = space.set_trashed(cmd.get("post"), action == "trash_post", jobs)
            jobs.cleanup.schedule()
            return result
        if action == "home":
            return {"project_id": pid}
        if action == "switch_project":
            return {"project_id": project(cmd.get("target_project")).id}
        if action == "project_name" and cmd.get("target_project") and jobs.busy(project_id=pid):
            raise ValueError("Hernoem dit project zodra de wachtrij klaar is.")
        if action in ("save_post_type", "delete_post_type", "weekday", "project_name", "calendar_exception"):
            return getattr(space, action)(cmd)
        if action in (
            "design",
            "redesign",
            "plan",
            "produce",
            "fragment",
            "revise",
            "build",
            "render",
            "image",
            "script",
            "search",
        ) and jobs.get(cmd["id"], pid):
            return {}
        if action in ("design", "redesign"):
            post_type_id = space.post_type(cmd.get("post_type_id"), optional=True)
            group = space.post_types.get(post_type_id, {})
            brief = cmd["brief"].strip() if isinstance(cmd.get("brief"), str) else ""
            if not brief:
                raise ValueError("Geef een opdracht op.")
            job = {
                "id": cmd["id"], "action": action, "project_id": pid, "post_type_id": post_type_id,
                "model": DEFAULT_MODEL,
            }
            if action == "redesign":
                key = cmd.get("blueprint_id", "")
                previous = space.blueprints.get(key)
                if key and (not previous or digest(previous) != cmd.get("blueprint_revision")):
                    raise ValueError("De blueprint is intussen gewijzigd. Open de laatste versie.")
                base = cmd["blueprint"]
                name = text(base["name"], "De blueprintnaam")
                make_blueprint(base | {"scene_specs": base["scenes"]})
                focus = cmd["focus"]
                if type(focus) is not int or not -1 <= focus < len(base["scenes"]):
                    raise ValueError("De actieve scène bestaat niet meer.")
                job.update(
                    blueprint_id=key, blueprint_revision=cmd.get("blueprint_revision"),
                    settings=dict(brief=brief, blueprint=base, focus=focus),
                )
            else:
                name = group.get("name", "")
                job["settings"] = dict(
                    brief=brief, project_name=space.projects[pid],
                    post_type_name=name,
                )
            job["title"] = f"{name or group.get('name') or 'Blueprint'} · {' '.join(brief.split())[:90]}"
            jobs.launch(job)
            return {}
        if action == "open_design":
            job = jobs.get(cmd["design_id"], pid)
            if (
                job.get("project_id") != pid
                or job.get("action") not in ("design", "redesign")
                or job.get("state") != "succeeded"
            ):
                raise ValueError("Dit ontwerp is niet beschikbaar in dit project.")
            return {"kind": job["action"], **job["result"]}
        if action == "metadata":
            return space.metadata(cmd)
        if action in ("idea", "plan", "produce"):
            if cmd.get("post"):
                post = space.post(cmd["post"])
                if jobs.busy(post=post["id"], project_id=pid):
                    raise ValueError(
                        "Deze post staat al in de wachtrij. Maak een variant voor een nieuwe opdracht."
                    )
            result = space.idea(cmd)
            if action == "idea":
                return result
            key = result["post"]
            jobs.launch(
                {
                    "id": cmd["id"],
                    "action": action,
                    "project_id": pid,
                    "project": key,
                    "title": space.post(key)["title"],
                    "settings": space.plan_input(key),
                }
            )
            return result
        if action == "blueprint":
            if "draft" in cmd:
                space.post(cmd["post"])
                Studio(owner, cmd["post"]).store(cmd["draft"], cmd["revision"])
                if cmd.get("version") == "draft":
                    cmd["snapshot"] = digest(cmd["draft"])
            return space.blueprint(cmd)
        if action == "open" and not cmd["project"]:
            return {}
        key = cmd["plan"] if action in ("build", "save_plan") else cmd["project"]
        post = space.post(key)
        if action == "open" and post["stage"] == "plan":
            return {}
        if action == "fragment":
            start, end = cmd.get("start"), cmd.get("end")
            prompt = cmd.get("prompt", "").strip()
            attachments = cmd.get("attachments", [])
            if not prompt or type(start) is not int or type(end) is not int or not 0 <= start < end:
                raise ValueError("Kies een fragment en beschrijf je wijziging.")
            if not isinstance(attachments, list) or not all(isinstance(a, dict) for a in attachments):
                raise ValueError("Ongeldige bijlagen voor het fragment.")
            if post["stage"] == "ready":
                if "draft" in cmd:
                    Studio(owner, key).store(cmd["draft"], cmd["revision"])
            elif post["stage"] != "plan" or not jobs.busy(post=key, project_id=pid):
                raise ValueError("Hervat eerst de productie om dit fragment aan te passen.")
            jobs.launch({
                "id": cmd["id"], "action": action, "project_id": pid, "project": key,
                "title": post["title"], "preview_id": stamp(), "prompt": prompt,
                "start": start, "end": end, "source_version": cmd.get("source_version"),
                "attachments": attachments,
            })
            return {"post": key}
        if action in ("build", "save_plan"):
            if jobs.busy(post=key, project_id=pid) or post["stage"] != "plan":
                raise ValueError("Dit storyboard is al in productie of niet beschikbaar.")
            if action == "save_plan" or "scenes" in cmd:
                save_plan(owner.post_path(key), cmd)
                refresh_post(owner, key)
                if action == "save_plan":
                    return {"post": key}
            jobs.launch(
                {
                    "id": cmd["id"],
                    "action": action,
                    "project_id": pid,
                    "project": key,
                    "title": post["title"],
                }
            )
            return {}
        studio = Studio(owner, key)
        if action == "video":
            studio.version(cmd["version"])
            return {}
        if action == "open":
            return {}
        if action == "final":
            result = studio.set_final(cmd["version"])
            refresh_post(owner, key)
            return {"post": key, **result}
        if action == "load_version":
            return {"selected_draft": studio.draft_for(cmd["version"])}
        if action == "voice_variants":
            from .revoice import voice_jobs

            tasks = voice_jobs(studio, post["title"], pid, cmd)
            jobs.launch_many(tasks)
            return {"post": key, "count": len(tasks)}
        if action == "revise":
            prompt = cmd.get("prompt", "").strip()
            if not prompt:
                raise ValueError("Beschrijf je wijziging.")
            if jobs.busy(post=key, project_id=pid):
                raise ValueError("Er loopt al een opdracht voor deze post.")
            version = cmd["version"]
            task = {
                "action": action,
                "preview_id": stamp(),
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
        if action not in (
            "save",
            "render",
            "script",
            "image",
            "search",
            "upload",
        ):
            raise ValueError("Onbekende actie")
        if action != "save" and jobs.busy(post=key, project_id=pid):
            raise ValueError("Voor deze post staat nog een taak in de wachtrij.")
        if "draft" in cmd:
            studio.store(cmd["draft"], cmd["revision"])
        if action == "upload":
            return {
                "files": [studio.upload(cmd["uid"], cmd["bytes"])],
                "uid": cmd["uid"],
            }
        if action != "save":
            jobs.launch({**cmd, "title": post["title"], "preview_id": stamp() if action == "render" else None})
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
                {
                    **s,
                    "events": events.get(s["id"], []),
                    "origin": source == studio.original,
                }
            )
    return sorted(rows, key=lambda s: s["start"])


def payload(
    active,
    jobs,
    *,
    poll=False,
    project_id=None,
    global_queue=False,
    job_id=None,
    previous=None,
    lazy=False,
    history_limit=100,
):
    jobs.cleanup.check_due()
    space = Workspace(project_id)
    owner = space.owner
    # Page details reuse the current overview. Do not lose a pending job transition.
    if lazy:
        return {"delta": True, "tick": previous, "job": {}}
    rows = jobs.items(None if global_queue else owner.id, limit=history_limit + 1)
    status = jobs.get(job_id, owner.id) if job_id else {}
    if status.get("project") != active:
        status = {}
    running = [r for r in rows if r["state"] in ("pending", "running")]
    history = [r for r in rows if r["state"] not in ("pending", "running")]
    has_more = len(history) > history_limit
    if has_more:
        rows.remove(history[-1])
    with owner.connect() as db:
        revision = db.execute("SELECT revision FROM project").fetchone()[0]
    tick = [owner.id, revision, rows[0]["id"] if rows else None,
            [[r["id"], r["state"]] for r in running]]
    work, current = live.current(owner.post_path(active), running, owner.id) if active else (None, {})
    if work:
        tick.extend(live.revision(work))
    info = {"job": status, "queue": rows, "global_queue": global_queue, "tick": tick,
            "older_jobs": has_more}
    if poll and previous == tick and (not status or status["running"]):
        return {"delta": True, **info}
    if (poll and work and previous and previous[:-1] == tick[:-1]
            and current["action"] in ("build", "produce")):
        return {"delta": True, **info, **live.feed(work, current)}
    overview = space.overview()
    names = [p["id"] for p in overview["posts"] if p["stage"] == "ready"]
    following = any(p["id"] == active and p["stage"] == "plan" for p in overview["posts"])
    selected = active if active in names or following else ""
    if not selected:
        info["job"] = {}
    data = {
        "projects": names, "project": selected, "voices": voice_options(),
        "music_tracks": music.tracks(owner),
        **info, "workspace": overview,
    }
    if not selected:
        return data
    if following:
        return data | live.snapshot(owner.post_path(selected))
    studio = Studio(owner, selected)
    draft = studio.draft()
    if current.get("action") in ("render", "revise") and (work / "draft.json").is_file():
        draft = load(work / "draft.json")
        data.update(live_preview=True, live_version=work.name)
    library = studio.library()
    for filename, info in library.items():
        try:
            info["src"] = contact_image(studio.source(filename, info))
        except (ValueError, OSError):
            info["src"] = ""
    from .proofs import proofs

    data["proofs"] = proofs(studio, draft, library)
    original = studio.defaults()
    media, soundtrack = live.montage(studio, draft, work, current)
    data.update(media)
    snapshots = {}
    for version in studio.versions():
        saved = load(studio.version(version) / "draft.json")
        ready = load(studio.version(version) / "ready.json")
        snapshots[version] = {
            "prompt": ready.get("prompt", ""),
            "base_version": ready.get("base_version", ""),
            "scenes": draft_info(saved, studio, library),
            "width": saved["width"], "height": saved["height"],
            "snapshot": digest(saved),
            "voice": saved.get("voice", ""),
            **music_settings(saved),
            "finishing": saved.get("finishing", ""),
        }
    track = music.track_path(studio.original, draft)
    credit = track.with_suffix(".json") if track and not draft.get("music_track") else None
    data.update(
        draft=draft,
        defaults=original,
        originalRevision=digest(original),
        revision=digest(draft),
        library=library,
        audio=preview(studio, draft, soundtrack),
        music_credit=music.credit(load(credit)) if credit and credit.is_file() else "",
        title=studio.board["title"],
        shots=studio.board["scenes"],
        settings=studio.project,
        versions=studio.versions(),
        final=studio.final_version(),
        snapshots=snapshots,
        usage=usage(studio),
    )
    return data
