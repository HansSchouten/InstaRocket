"""Project music library and reusable, post-local soundtrack files."""

import base64
import json
import os
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from instarocket.storage import digest, load, save
from instarocket.studio.blueprint import music_settings

AUDIO_EXTENSIONS = {".mp3", ".wav", ".ogg", ".oga", ".opus", ".m4a", ".aac", ".flac", ".aiff", ".webm"}


def tracks(owner):
    folder = owner.root / "assets" / "audio"
    return sorted((p.name for p in folder.iterdir()
                   if p.suffix.lower() in AUDIO_EXTENSIONS and p.is_file() and p.resolve() == p),
                  key=str.casefold)


def upload(owner, name, data):
    from .media_search.music import convert_audio

    folder = owner.root / "assets" / "audio"
    stem = Path(name).stem.strip()
    if not stem or os.path.isreserved(stem) or Path(stem).name != stem:
        raise ValueError("Kies een geldige bestandsnaam.")
    with TemporaryDirectory(dir=folder) as temp:
        path = Path(temp) / "upload.m4a"
        convert_audio(base64.b64decode(data, validate=True), path)
        target = folder / f"{stem}.m4a"
        index = 1
        while target.exists() or target.is_symlink():
            index += 1
            target = folder / f"{stem} ({index}).m4a"
        path.rename(target)
    return target.name


def track_path(root, settings):
    """The same musical direction reuses one recording across edits of this post."""
    if not settings.get("background_music"):
        return None
    name = settings.get("music_track")
    if name:
        if Path(name).name != name or os.path.isreserved(name) or Path(name).suffix.lower() not in AUDIO_EXTENSIONS:
            raise ValueError("Kies een audiobestand uit dit project.")
        path = root / "music" / name
    else:
        path = root / "music" / "ai" / (digest(settings.get("music_prompt", "").strip()) + ".m4a")
    if path.resolve() != path or path.is_symlink():
        raise ValueError("Ongeldig pad voor de achtergrondmuziek.")
    return path


def prepare(log, root, project, settings):
    """Resolve music only when producing a video, never on a storyboard read or save."""
    project.update(music_settings(settings))
    project["music"] = None
    project.pop("music_source", None)
    project.pop("music_direction", None)
    target = track_path(root, project)
    if target is None:
        return
    if project["music_track"]:
        if not target.is_file():
            source = root.parent.parent / "assets" / "audio" / target.name
            if root.parent.name != "posts" or source.resolve() != source or not source.is_file():
                raise ValueError("Het muziekbestand ontbreekt. Kies een ander nummer of laat AI zoeken.")
            target.parent.mkdir(exist_ok=True)
            with TemporaryDirectory(dir=target.parent) as temp:
                shutil.copyfile(source, Path(temp) / target.name)
                (Path(temp) / target.name).replace(target)
    else:
        metadata = target.with_suffix(".json")
        if target.is_file() and metadata.is_file():
            source = load(metadata)
            log.event("cached", message=f"Muziek hergebruikt · {source['title']}")
        else:
            from .media_search.music import acquire

            brief = {
                "music_direction": project["music_prompt"],
                "video_brief": project.get("prompt"),
                "style": (project.get("blueprint") or {}).get("instructions"),
                "seconds": project["duration"],
                "voiceover": bool(project.get("voice")),
                "scenes": [s.get("title") or s.get("subject") for s in settings["scenes"]],
            }
            try:
                source = acquire(log, json.dumps(brief, ensure_ascii=False), target)
            except ValueError as exc:
                log.event("progress", message=f"AI verzorgt de muziek tijdens de productie. {exc}")
                project["music_direction"] = (
                    "Find or create fitting background music and mix it into the final video. "
                    + project["music_prompt"]
                )
                return
            save(metadata, source)
        project["music_source"] = source
    project["music"] = target.relative_to(root).as_posix()


def credit(source):
    if not source:
        return ""
    return "Muziek · " + " · ".join(source[k] for k in (
        "title", "author", "page", "license", "license_url"
    ) if source.get(k))
