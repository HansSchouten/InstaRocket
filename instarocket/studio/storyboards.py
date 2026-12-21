"""Storyboard review before media collection, including recovery of interrupted renders."""

import re
from itertools import pairwise

from instarocket.rendering.video import frame_cuts
from instarocket.storage import digest, load, save


def existing_shot(root, shot):
    """Mirror the production pipeline's resume checks without requesting new media."""
    if shot["source"] == "graphic":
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
    revision = digest([board, edit])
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
                "existing": existing_shot(root, shot),
                "name": style.get("name") or shot["subject"],
                "role": style.get("role", ""),
                "layout": style.get("layout", "standard"),
                "voice_mode": style.get("voice_mode", "ai"),
                "screen_mode": style.get("screen_mode", "ai"),
                "frames": end - start,
                "motion": style.get("motion", "auto"),
                **{field: row.get(field, "") for field in ("title", "line", "narration")},
            }
        )
    return {
        "name": root.name,
        "title": board["title"],
        "scenes": scenes,
        "revision": revision,
        "copy_origin": "rendered" if edit else board["copy_origin"],
        "mode": project["mode"],
        "caption": (edit or board)["caption"],
        "hashtags": " ".join((edit or board)["hashtags"]),
        "extra": (edit or board).get("max_extra_ai", project.get("max_extra_ai", 2)),
        "width": project.get("width", 1080),
        "height": project.get("height", 1920),
        "duration": duration,
        "voice": project.get("voice", ""),
        "type_name": template.get("name", ""),
    }


def _text(row, key, limit, label, *, single_line=False):
    value = row.get(key, "")
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f"{label} mag maximaal {limit} tekens bevatten.")
    return " ".join(value.split()) if single_line else value.strip()


def save_plan(root, cmd):
    """Edit the copy and uncached media requests for the selected storyboard."""
    board, project, edit = _files(root)
    if cmd.get("plan_revision") != digest([board, edit]):
        raise ValueError("Het storyboard is intussen gewijzigd. Open het opnieuw.")
    rows = cmd.get("scenes")
    if not isinstance(rows, list) or len(rows) != len(board["scenes"]):
        raise ValueError("Het aantal scènes is gewijzigd. Open het storyboard opnieuw.")
    layout = (project.get("blueprint") or {}).get("scenes", [])
    target = edit or board
    for i, (shot, values) in enumerate(zip(target["scenes"], rows, strict=True)):
        if not isinstance(values, dict):
            raise TypeError("Controleer de scène-instellingen.")
        style = layout[i] if layout else {}
        screen = style.get("screen_mode") != "off" and style.get("layout") != "clean"
        shot["title"] = _text(values, "title", 43, "De titel", single_line=True) if screen else ""
        shot["line"] = _text(values, "line", 80, "De tweede regel", single_line=True) if screen else ""
        spoken = project.get("voice") and style.get("voice_mode") != "off"
        shot["narration"] = _text(values, "narration", 400, "De spreektekst") if spoken else ""
        if edit:
            continue
        shot["visual"] = _text(values, "visual", 4000, "De beeldregie")
        if shot["source"] in ("web", "ai") and not existing_shot(root, shot):
            description = _text(values, "description", 32000, "De beeldopdracht")
            if not description:
                raise ValueError(f"Vul de beeldopdracht van scène {i + 1} in.")
            if shot["source"] == "ai":
                shot["image_prompt"] = description
            elif description != shot["query"]:
                shot.update(query=description, alternate=description, subject=description)
    target["caption"] = _text(cmd, "caption", 6000, "De caption")
    tags = _text(cmd, "hashtags", 1000, "De hashtags").split()
    if any(not re.fullmatch(r"#?\w+", tag) for tag in tags):
        raise ValueError("Scheid hashtags met spaties en gebruik geen leestekens.")
    target["hashtags"] = list(dict.fromkeys("#" + tag.lstrip("#") for tag in tags))
    extra = cmd.get("extra")
    if type(extra) is not int or not 0 <= extra <= 16:
        raise ValueError("Kies een limiet van 0 tot en met 16 extra AI-beelden.")
    target["max_extra_ai"] = extra
    if edit:
        # Keep the existing crop, photo and voice cache on a retry.
        save(root / "edit.json", edit)
    else:
        board["copy_origin"] = "approved"
        save(root / "storyboard.json", board)
