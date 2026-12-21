"""Storyboard review before media collection, including recovery of interrupted renders."""

import re
from contextlib import ExitStack
from itertools import pairwise
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

from instarocket.generation.media import graphic_edit
from instarocket.rendering.video import FPS, frame_cuts
from instarocket.storage import digest, load, save
from instarocket.voice.synthesis import check_voice

from .blueprint import OPTIONS, make_blueprint, materialize, music_settings, text


def existing_shot(root, shot):
    """Mirror the production pipeline's resume checks without requesting new media."""
    if shot["source"] not in {"web", "ai"}:
        return ""
    assets = root / "assets"
    stem = f"{shot['id']:02}"
    choices = assets / f"{stem}-choices.json"
    if (assets / f"{stem}.png").is_file():
        return "AI-beeld"
    if shot["source"] == "web" and choices.is_file():
        photos = load(choices)
        if photos and all((assets / p["file"]).is_file() for p in photos):
            return "Webfoto’s"
    return ""


def _files(root):
    board = load(root / "storyboard.json")
    project = load(root / "project.json")
    edit = root / "edit.json"
    return board, project, load(edit) if edit.is_file() else None


def plan_details(root):
    board, project, edit = _files(root)
    revision = digest([board, project, edit])
    template = project.get("blueprint") or {}
    duration = project.get("duration", 30)
    shots = board["scenes"]
    layout = template.get("scenes") or [{} for _ in shots]
    cuts = frame_cuts(layout, duration)
    scenes = []
    for i, (start, end) in enumerate(pairwise(cuts)):
        shot, style = shots[i], layout[i]
        row = edit["scenes"][i] if edit else shot
        scenes.append(
            {
                **shot,
                "index": i,
                "existing": existing_shot(root, shot),
                "name": style.get("name") or shot["subject"],
                "role": style.get("role", ""),
                "layout": style.get("layout", "standard"),
                "voice_mode": style.get("voice_mode", "ai"),
                "screen_mode": style.get("screen_mode", "ai"),
                "frames": end - start,
                "motion": style.get("motion", "auto"),
                "transition": style.get("transition", "cut"),
                "text_position": style.get("text_position", "auto"),
                "palette": style.get("palette", []),
                "kicker": style.get("kicker", ""),
                **{field: row.get(field, shot.get(field, "")) for field in ("title", "line", "narration")},
            }
        )
    return {
        "name": root.name,
        "title": board["title"],
        "scenes": scenes,
        "revision": revision,
        "copy_origin": board["copy_origin"],
        "caption": (edit or board)["caption"],
        "hashtags": " ".join((edit or board)["hashtags"]),
        "width": project.get("width", 1080),
        "height": project.get("height", 1920),
        "duration": duration,
        "voice": project.get("voice", ""),
        "finishing": board.get("finishing", project.get("finishing", template.get("finishing", ""))),
        **music_settings(board),
        "blueprint_name": template.get("name", ""),
    }


def _update_media(shot, source, values):
    previous = shot["source"]
    old_prompt = shot.get("image_prompt" if previous == "ai" else "query", "")
    old_visual = shot.get("visual", "")
    visual = text(values.get("visual", old_visual), "De beeldregie")
    changed = previous != source or visual != old_visual
    shot.update(source=source, visual=visual)
    if source != "web":
        shot.pop("query", None)
        shot.pop("alternate", None)
    if source != "ai":
        shot.pop("image_prompt", None)
    if source not in {"web", "ai"}:
        return changed
    description = text(values.get("description", old_prompt), "De beeldopdracht") or visual or shot["subject"]
    if source == "ai":
        shot["image_prompt"] = description
    elif previous != source or old_prompt != description:
        shot.update(query=description, alternate=description, subject=description)
    return changed or old_prompt != description


def _remap_media(assets, sources, old_count, temp, rollback):
    """Stage old slots before copying so swaps and duplicates never overwrite a source."""
    if not assets.is_dir():
        return
    moved = {i for i, source in enumerate(sources, 1) if i != source}
    moved.update(range(len(sources) + 1, old_count + 1))
    if not moved:
        return
    for path in assets.iterdir():
        match = re.fullmatch(r"(\d+)(?:\.png|-choices\.json|-\d+\.jpg)", path.name)
        if match and int(match[1]) in moved and path.is_file():
            backup = path.rename(temp / path.name)
            rollback.callback(backup.replace, path)

    for number, source in enumerate(sources, 1):
        if not source or number == source:
            continue
        origin = temp if source in moved else assets
        png = origin / f"{source:02}.png"
        if png.is_file():
            target = assets / f"{number:02}.png"
            rollback.callback(target.unlink, missing_ok=True)
            copyfile(png, target)
            continue
        photos = load(origin / f"{source:02}-choices.json")
        for i, photo in enumerate(photos, 1):
            target = assets / f"{number:02}-{i}.jpg"
            rollback.callback(target.unlink, missing_ok=True)
            copyfile(origin / f"{source:02}-{i}.jpg", target)
            photo["file"] = target.name
        target = assets / f"{number:02}-choices.json"
        rollback.callback(target.unlink, missing_ok=True)
        save(target, photos)


def _commit(root, board, project, edit, sources, old_count):
    """Keep the previous copy and cache together if a file is locked during save."""
    documents = {"project.json": project, "storyboard.json": board}
    if edit:
        documents["edit.json"] = edit
    with TemporaryDirectory(dir=root) as temp, ExitStack() as rollback:
        _remap_media(root / "assets", sources, old_count, Path(temp), rollback)
        for name, data in documents.items():
            path = root / name
            backup = copyfile(path, Path(temp) / name)
            save(path, data)
            rollback.callback(backup.replace, path)
        rollback.pop_all()


def save_plan(root, cmd):
    """Apply changes to this production's copy of the blueprint and its storyboard."""
    board, project, edit = _files(root)
    if cmd.get("plan_revision") != digest([board, project, edit]):
        raise ValueError("Het storyboard is intussen gewijzigd. Open het opnieuw.")
    rows = cmd.get("scenes")
    if not isinstance(rows, list) or not rows:
        raise ValueError("Voeg eerst een scène toe.")
    template = project["blueprint"]
    template.update(width=cmd.get("width", template["width"]), height=cmd.get("height", template["height"]))
    original = board["scenes"]
    blank = {
        "frames": 4 * FPS, "source": "graphic", "layout": "standard",
        "motion": "auto", "transition": "cut", "text_position": "auto",
        "screen_mode": "ai", "voice_mode": "ai",
    }
    specs = []
    keys = ("index", "name", "role", "frames", "visual", "kicker", "palette", *OPTIONS)
    for values in rows:
        if not isinstance(values, dict) or "index" not in values:
            raise TypeError("Controleer de scène-instellingen.")
        index = values["index"]
        if index is not None and (type(index) is not int or not 0 <= index < len(original)):
            raise ValueError("De gekozen scène ontbreekt in het storyboard.")
        base = template["scenes"][index] if index is not None else blank
        specs.append(base | {key: values[key] for key in keys if key in values})
    template.update(make_blueprint(template | {"scene_specs": specs}, previous=template))
    shots, edits, sources = [], [], []
    for number, (style, values) in enumerate(zip(template["scenes"], rows, strict=True), 1):
        index = values["index"]
        if index is None:
            shot = {"source": "graphic", "subject": style["name"]}
            row = graphic_edit()
        else:
            shot = original[index].copy()
            row = edit["scenes"][index].copy() if edit else shot
        for field in ("title", "line", "narration"):
            shot[field] = text(values.get(field, row.get(field, shot.get(field, ""))), "De scènetekst")
        if style["screen_mode"] == "fixed":
            style.update(title=shot["title"], line=shot["line"])
        if style["voice_mode"] == "fixed":
            style["speech"] = shot["narration"]
        changed = _update_media(shot, style["source"], values)
        reuse = index is not None and not changed and existing_shot(root, shot)
        sources.append(index + 1 if reuse else None)
        shot["id"] = number
        shots.append(shot)
        if edit:
            if not reuse:
                row.update(graphic_edit())
            row.update({key: shot[key] for key in ("title", "line", "narration")})
            row.update({key: style[key] for key in (
                "frames", "motion", "layout", "screen_mode", "voice_mode", "text_position",
            )})
            edits.append(row)
    board["scenes"] = shots
    if edit:
        edit["scenes"] = edits
    current = edit or board
    caption = text(cmd.get("caption", current["caption"]), "De caption")
    tags = text(cmd.get("hashtags", " ".join(current["hashtags"])), "De hashtags").split()
    hashtags = list(dict.fromkeys("#" + tag.lstrip("#") for tag in tags if tag.lstrip("#")))
    music = music_settings(board | cmd)
    voice = check_voice(cmd.get("voice", project.get("voice", "")))
    finishing = text(cmd.get("finishing", board.get("finishing", project.get("finishing", ""))), "De nabewerking")
    template.update(voice=voice, finishing=finishing, **music)
    settings = materialize(template)
    if project["mode"] not in ("auto", "hybrid"):
        project["mode"] = settings["mode"]
    project.update(width=settings["width"], height=settings["height"],
                   voice=voice, finishing=finishing, duration=settings["duration"], **music)
    board.update(copy_origin="approved", caption=caption, hashtags=hashtags, finishing=finishing, **music)
    if edit:
        edit.update(caption=caption, hashtags=hashtags)
    _commit(root, board, project, edit, sources, len(original))
