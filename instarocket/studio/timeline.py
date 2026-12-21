"""Non-destructive clip edits. Draft references move with the scene they cover."""

import re
from threading import RLock

from instarocket.rendering.previews import timeline
from instarocket.rendering.render import verify
from instarocket.rendering.video import FPS, run
from instarocket.storage import load, save

from . import fragments

# The UI can save a draft as a worker completes a clip. Serialize the final read/write only.
draft_lock = RLock()


def footage(draft):
    scenes = []
    for row in draft["scenes"]:
        scene = {k: v for k, v in row.items() if k != "fragments"}
        if scene.get("screen_mode") == "off":
            scene.pop("layout", None)
            scene.pop("text_position", None)
        scenes.append(scene)
    return {
        **{k: v for k, v in draft.items() if k not in ("caption", "hashtags")},
        "scenes": scenes,
    }


def _renders(studio):
    yield studio.original, footage(studio.defaults())
    for key in studio.versions():
        folder = studio.version(key)
        saved = load(folder / "draft.json")
        if not any(row.get("fragments") for row in saved["scenes"]) and (folder / "reel.mp4").is_file():
            yield folder, footage(saved)


def source(studio, draft):
    """Match the underlying composition, without baking earlier replacements into it twice."""
    base = footage(draft)
    return next((folder for folder, saved in _renders(studio) if saved == base), None)


def _sound(draft):
    return (
        tuple(draft.get(k) for k in ("voice", "background_music", "music_track", "music_prompt")),
        [(s["uid"], s["frames"], s.get("narration"), s.get("voice_mode")) for s in draft["scenes"]],
    )


def preview_sources(studio, draft):
    """Keep the original media offsets when a scene moves or its neighbours change."""
    target = footage(draft)
    wanted = {s["uid"]: s for s in target["scenes"]}
    sound, audio = _sound(target), None
    matches = {}
    for folder, saved in _renders(studio):
        movie = folder / "reel.mp4"
        if saved == target:
            return movie, movie, []
        if audio is None and _sound(saved) == sound:
            audio = movie
        offset = 0
        for old in saved["scenes"]:
            uid = old["uid"]
            scene = wanted.get(uid)
            if scene and old.get("file") == scene.get("file") and old.get("source") == scene.get("source"):
                exact = scene == old
                # Local photos/graphics can be redrawn. Free-form video has no local substitute.
                if exact or (scene.get("source") == "custom" and not scene.get("file")):
                    score = (exact, saved.get("finishing") == target.get("finishing"), movie == audio)
                    if uid not in matches or score > matches[uid][0]:
                        matches[uid] = (score, movie, offset, old)
            offset += old["frames"]
    spans, at = [], 0
    for scene in target["scenes"]:
        if match := matches.get(scene["uid"]):
            _, movie, offset, old = match
            spans.append({
                "path": movie, "start": at, "end": at + min(scene["frames"], old["frames"]),
                "offset": offset, "base": True,
                "overlay": old.get("screen_mode") == "off" and scene.get("screen_mode") != "off",
            })
        at += scene["frames"]
    return None, audio, spans


def task(root, key, *, create=False):
    if not isinstance(key, str) or not re.fullmatch(r"\d{8}-\d{6}-\d{6}", key):
        raise ValueError("Ongeldig fragment.")
    # Resolve only existing directories. The first job can be creating both
    # levels while the live preview polls the queue on another thread.
    folder = root.resolve(strict=True)
    for name in ("tasks", key):
        folder = folder / name
        if create:
            folder.mkdir(exist_ok=name == "tasks")
        if folder.resolve(strict=True) != folder:
            raise ValueError("Ongeldige fragmentmap.")
    return folder


def patches(root, draft):
    result, info = [], {}
    at = 0
    for scene in draft["scenes"]:
        for ref in scene.get("fragments", []):
            folder = task(root, ref["id"])
            if folder not in info:
                info[folder] = load(folder / "fragment.json")
            meta = info[folder]
            a, frames, offset = ref["at"], ref["frames"], ref["offset"]
            if (not all(type(n) is int and n >= 0 for n in (a, frames, offset))
                    or offset + frames > meta["frames"]):
                raise ValueError("Ongeldige fragmentduur.")
            stop = min(scene["frames"], a + frames)
            if stop > a:
                result.append({
                    "start": at + a, "end": at + stop, "offset": offset,
                    "path": folder / "clip.mp4", "audio": meta["audio"], "label": meta["prompt"],
                })
        at += scene["frames"]
    return result


def edit(studio, cmd, progress):
    previous = studio.draft()
    key = cmd.get("source_version")
    draft = studio.draft_for(key) if key else previous
    if key and footage(previous) == footage(draft):
        draft = previous
    start, end = cmd["start"], cmd["end"]
    folder = task(studio.base, cmd["preview_id"], create=True)
    movie, audio, spans = preview_sources(studio, draft)
    result = fragments.generate(
        studio, folder, movie, [*spans, *patches(studio.base, draft)],
        start, end, cmd["prompt"], draft, progress, audio_base=audio,
        attachments=cmd.get("attachments", []),
    )
    save(folder / "fragment.json", {
        "prompt": cmd["prompt"], "frames": end - start, "audio": result["audio"],
    })
    with draft_lock:
        current = studio.draft()
        if footage(current) != footage(previous):
            raise ValueError("De montage is ondertussen gewijzigd. Het fragment staat in de taakmap.")
        if draft is not previous:
            current = draft
        at = 0
        for scene in current["scenes"]:
            left, right = max(at, start), min(at + scene["frames"], end)
            if right > left:
                scene.setdefault("fragments", []).append({
                    "id": folder.name, "at": left - at, "frames": right - left, "offset": left - start,
                })
            at += scene["frames"]
        save(studio.path, current)
    return {**result, "fragment": folder.name, "start": start, "end": end}


def preview_clips(spans):
    clips, shots, by_movie = [], [], {}
    for span in spans:
        start, end, offset = (span[k] / FPS for k in ("start", "end", "offset"))
        path = span["path"]
        clip = dict(span, start=start, end=end, offset=offset, kind="video")
        if not span.get("base"):
            clip["fragment"] = path.parent.name
        clips.append(clip)
        if span.get("audio"):
            clips.append(dict(clip, kind="audio"))
        if path not in by_movie:
            _, by_movie[path] = timeline(path.parent, media=False)
        for marker in by_movie[path]:
            a = max(start, start + marker["start"] - offset)
            b = min(end, start + marker["end"] - offset)
            if b > a:
                shots.append(dict(marker, start=a, end=b))
    return clips, shots


def export_fragments(log, base, patches, draft):
    """Assemble only on explicit export. The source and all previous versions stay intact."""
    folder = log.root
    frames = sum(s["frames"] for s in draft["scenes"])
    video = folder / "reel.mp4"
    output = folder / "composed.mp4" if base == video else video
    with log.track("Fragmenten samenvoegen", status="Samenvoegen"):
        fragments.compose(base, patches, output, frames)
        checked = verify(output, frames / FPS, draft["width"], draft["height"])
        if output != video:
            output.replace(video)
        save(log.debug / "ffprobe.json", checked)
        run("ffmpeg", "-y", "-v", "error", "-ss", min(1.45, (frames - 1) / FPS),
            "-i", video, "-frames:v", "1", "-q:v", "2", folder / "cover.jpg")
        credit_files = [folder / "credits.txt", *(p["path"].parent / "credits.txt" for p in patches)]
        credits = "\n".join(p.read_text(encoding="utf-8-sig").strip()
                            for p in dict.fromkeys(credit_files) if p.is_file()).strip()
        (folder / "credits.txt").write_text(credits, encoding="utf-8")
        (folder / "post.txt").write_text(
            "\n\n".join(filter(None, (draft["caption"], draft["hashtags"], credits))) + "\n",
            encoding="utf-8",
        )
