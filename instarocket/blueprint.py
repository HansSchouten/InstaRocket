"""Reusable editing choices, deliberately separate from a post's subject matter."""

import json
import re

from PIL import Image, ImageOps

from .render import FPS, validate_dimensions


def _text(value, label, limit):
    if not isinstance(value, str) or len(value.strip()) > limit:
        raise ValueError(f"{label} mag maximaal {limit} tekens bevatten.")
    return value.strip()


def _default_role(index, count):
    if index == 0:
        return "Opening"
    if index == count - 1:
        return "Afsluiting"
    return "Onderwerp" if index % 2 else "Detail"


def _source(studio, row, photo):
    # A previous search failure must not permanently turn a web slot into a
    # paid generation. An AI image selected by the editor is an explicit choice.
    if photo["kind"] != "ai":
        return "web"
    if not photo.get("added") and photo.get("uid") == row["uid"]:
        return studio.board["scenes"][row["uid"] - 1].get("source", "ai")
    return "ai"


def _palette(path, row, width, height):
    """Keep only the three dominant colours of the visible crop."""
    with Image.open(path) as raw:
        raw.thumbnail((160, 160))
        image = ImageOps.exif_transpose(raw).convert("RGB")
    w, h = image.size
    cw, ch = max(1, min(w, round(h * width / height))), max(1, min(h, round(w * height / width)))
    x = max(0, min(w - cw, round(w * row["focus_x"] / 100 - cw / 2)))
    y = max(0, min(h - ch, round(h * row["focus_y"] / 100 - ch / 2)))
    colors = image.crop((x, y, x + cw, y + ch)).quantize(3).convert("RGB").getcolors()
    return [f"#{r:02x}{g:02x}{b:02x}" for _, (r, g, b) in sorted(colors, reverse=True)]


def make_blueprint(studio, draft, name, instructions, roles):
    """Freeze the current cut in display order. No model or source files are copied."""
    from .fauna import format_of
    from .studio import validate

    name = _text(name, "De naam", 80)
    if not name:
        raise ValueError("Geef het posttype een naam.")
    instructions = _text(instructions, "De stijlbeschrijving", 32000)
    rows = draft["scenes"]
    if len(rows) > 16:
        raise ValueError("Een blueprint kan maximaal 16 scènes bevatten.")
    if roles == []:
        roles = [""] * len(rows)
    if not isinstance(roles, list) or len(roles) != len(rows):
        raise ValueError("Controleer de rol van iedere scène.")
    project = studio.project
    width, height = validate_dimensions(project.get("width", 1080), project.get("height", 1920))
    library = studio.library()
    validate(draft, library, len(studio.board["scenes"]), studio.duration)
    scenes = []
    for i, (row, role) in enumerate(zip(rows, roles, strict=True)):
        photo = library[row["file"]]
        role = _text(role, f"De rol van scène {i + 1}", 160)
        scenes.append(
            {
                "role": role or _default_role(i, len(rows)),
                "source": _source(studio, row, photo),
                "frames": row["frames"],
                "motion": row["motion"],
                "palette": _palette(studio.source(row["file"], photo), row, width, height),
                "title_words": len(row["title"].split()),
                "title_uppercase": row["title"].isupper(),
                "line_words": len(row["line"].split()),
                "line_question": row["line"].rstrip().endswith("?"),
            }
        )
    sources = {s["source"] for s in scenes}
    mode = "hybrid" if len(sources) > 1 else scenes[0]["source"]
    limit = project.get("max_extra_ai", 2) if mode == project.get("mode") == "hybrid" else 0
    caption = draft["caption"].strip()
    return {
        **(
            {"format": format_of(project)}
            if format_of(project) and len(rows) == len(project["blueprint"]["scenes"])
            else {}
        ),
        "name": name,
        "instructions": instructions,
        "width": width,
        "height": height,
        "duration": studio.duration,
        "mode": mode,
        "mood": studio.board.get("mood", "bright"),
        "music": project.get("music"),
        "voice": draft.get("voice", project.get("voice", "")),
        "max_extra_ai": limit,
        "scenes": scenes,
        "caption_sentences": len(re.split(r"(?<=[.!?])\s+", caption)) if caption else 0,
        "caption_question": caption.endswith("?"),
        "tag_count": min(5, len(draft["hashtags"].split())),
    }


def blueprint_prompt(template, duration, mode):
    """Send only reusable style and structure, never the source post, title or local paths."""
    if not template:
        return ""
    scenes = template["scenes"]
    if (
        not 2 <= len(scenes) <= 16
        or any(type(s["frames"]) is not int or s["frames"] < 2 * FPS for s in scenes)
        or sum(s["frames"] for s in scenes) != duration * FPS
        or template["duration"] != duration
        or template["mode"] != mode
        or any(s["source"] not in {"web", "ai"} for s in scenes)
        or any(s["source"] != mode for s in scenes if mode != "hybrid")
        or any(s["motion"] not in {"auto", "still", "in", "out"} for s in scenes)
    ):
        raise ValueError("De blueprint past niet bij de duur, beeldbronnen of camerabewegingen.")
    style = {
        k: template[k]
        for k in ("instructions", "mood", "caption_sentences", "caption_question", "tag_count")
        if k in template
    }
    style["scenes"] = [
        {
            k: s[k]
            for k in (
                "role",
                "source",
                "frames",
                "motion",
                "palette",
                "title_words",
                "title_uppercase",
                "line_words",
                "line_question",
            )
            if k in s
        }
        for s in scenes
    ]
    return f"""Use the following blueprint as style data. Keep its exact scene order and roles.
Create all subjects, searches, copy and hashtags afresh for the NEW brief. Replace names,
species and places from examples with relevant local equivalents. Keep visual details factual.
Match the palette and lighting per shot where natural. Keep real subjects true to their colours.
Frames give the pacing at {FPS} fps. Word counts indicate approximate text length, zero means
leave that text slot empty. Style data: {json.dumps(style, ensure_ascii=False, separators=(",", ":"))}
"""
