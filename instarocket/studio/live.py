"""Read the current production without creating or saving an editor draft."""

from types import SimpleNamespace

from PIL import Image

from instarocket.rendering.previews import INDEX, timeline
from instarocket.rendering.video import FPS
from instarocket.storage import load

from .audio_preview import preview
from .blueprint import music_settings
from .editor import asset, contact_image
from .proofs import proofs
from .timeline import patches, preview_clips, preview_sources, task


def current(root, queue, owner_id):
    """Only follow the running task in the open post, never a sibling version."""
    for job in queue:
        if (job["project_id"] != owner_id or job["project"] != root.name
                or job["state"] != "running"):
            continue
        if job["action"] in ("build", "produce"):
            return root, job
        key = job.get("preview_id")
        if key and job["action"] == "fragment":
            # The worker marks the job as running before it creates the folder.
            # Keep displaying the committed edit until the preview is available.
            try:
                return task(root, key), job
            except (OSError, ValueError):
                return None, job
        if key and job["action"] in ("render", "revise"):
            return root / "renders" / key, job
    return None, {}


def feed(root, job):
    clips, markers = timeline(root)
    if job.get("action") == "fragment":
        shift, end = job["start_frame"] / FPS, job["end_frame"] / FPS
        for item in clips + markers:
            item["start"] += shift
            item["end"] = min(end, item["end"] + shift)
        clips = [c for c in clips if c["end"] > c["start"]]
        markers = [m for m in markers if m["end"] > m["start"]]
    return {"_clips": clips, "markers": markers}


def montage(studio, draft, work, job):
    """An underlying render, committed draft fragments and any in-flight replacements."""
    movie, audio, spans = preview_sources(studio, draft)
    clips, markers = preview_clips([*spans, *patches(studio.base, draft)])
    if movie:
        _, original = timeline(movie.parent, media=False)
        markers = original + markers
    if work:
        part = feed(work, job)
        clips.extend(part["_clips"])
        markers.extend(part["markers"])
    return {"_render_movie": movie, "_clips": clips, "markers": markers}, audio


def _modified(path):
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return 0


def revision(root):
    # Inspect only the open production. Send timestamps as strings through JavaScript.
    paths = [root / name for name in (
        "project.json", "storyboard.json", "edit.json", "voiceover.txt", "assets", "preview",
        "draft.json",
    )]
    paths.extend((root / "assets").glob("*.png"))
    paths.extend((root / "preview").glob("*.jpg"))
    return str(max(map(_modified, paths))), str(_modified(root / INDEX))


def _image(folder, name):
    try:
        return contact_image(asset(folder, name))
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        # A file can still be arriving while the player is open.
        return ""


def _media(folder, row):
    stem = f"{row['uid']:02}"
    if row["source"] not in ("ai", "web"):
        return None
    if (folder / f"{stem}.png").is_file():
        return f"{stem}.png"
    choices = folder / f"{stem}-choices.json"
    if choices.is_file():
        photos = load(choices)
        choice = row.get("choice") or 1
        if 1 <= choice <= len(photos):
            return photos[choice - 1]["file"]
    return None


def snapshot(root):
    project = load(root / "project.json")
    board = load(root / "storyboard.json")
    shots = board["scenes"]
    specs = project["blueprint"]["scenes"]
    edit = root / "edit.json"
    edits = load(edit)["scenes"] if edit.is_file() else [{} for _ in shots]
    scenes, library = [], {}
    for i, (spec, shot, selection) in enumerate(zip(specs, shots, edits, strict=True), 1):
        row = {"focus_x": 50, "focus_y": 50, **spec, **shot, **selection, "uid": i, "file": None}
        name = _media(root / "assets", row)
        if name and (src := _image(root / "assets", name)):
            row["file"] = name
            library[name] = {"kind": "ai" if name.endswith(".png") else "web", "src": src, "uid": i}
        scenes.append(row)
    draft = {
        "scenes": scenes, "width": project["width"], "height": project["height"],
        "voice": project.get("voice", ""), **music_settings(project),
    }
    studio = SimpleNamespace(original=root, project=project)
    layers = proofs(studio, draft, library)
    updated = _modified(root / "storyboard.json")
    for i, layer in enumerate(layers, 1):
        name = f"{i}.jpg"
        if _modified(root / "preview" / name) > updated:
            layers[i - 1] = {**layer, "still": _image(root / "preview", name)}
    # Mix cached recordings only once the speaker has finished the complete script.
    has_audio = (root / "voiceover.txt").is_file() or project.get("music")
    return {
        **feed(root, {}),
        "live_preview": True, "draft": draft, "shots": shots, "settings": project,
        "title": board["title"], "library": library, "proofs": layers,
        "audio": preview(studio, draft) if has_audio else "",
    }
