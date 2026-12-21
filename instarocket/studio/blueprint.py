"""An ordered list of independent scene specifications is the source of truth."""

import re
import uuid

from PIL import Image, ImageOps

from instarocket.rendering.formats import LAYOUTS, SOURCES
from instarocket.rendering.video import FPS, validate_dimensions
from instarocket.voice.synthesis import check_voice

SCENE_TEXT = ("role", "visual", "onscreen", "narration", "kicker", "title", "line", "speech")
OPTIONS = {
    "source": SOURCES,
    "layout": LAYOUTS,
    "motion": {"auto", "still", "in", "out"},
    "transition": {"cut", "fade", "smoothleft", "smoothup", "hblur"},
    "text_position": {"auto", "top", "center", "bottom"},
    "screen_mode": {"ai", "fixed", "off"},
    "voice_mode": {"ai", "fixed", "off"},
}


def text(value, label):
    if not isinstance(value, str):
        raise ValueError(f"{label} moet tekst zijn.")
    return value.strip()


def music_settings(values):
    enabled = values.get("background_music", False)
    track = values.get("music_track", "")
    if not isinstance(enabled, bool) or not isinstance(track, str):
        raise ValueError("Controleer de instellingen voor achtergrondmuziek.")
    return {
        "background_music": enabled,
        "music_track": track,
        "music_prompt": text(values.get("music_prompt", ""), "De muziekomschrijving"),
    }


def scene_spec(values, number):
    name = text(values.get("name", ""), "De scènenaam") or f"Scène {number}"
    frames = values.get("frames")
    if type(frames) is not int or frames < 1:
        raise ValueError(f"{name} moet minstens één frame duren.")
    result = {"name": name, "frames": frames}
    for key, choices in OPTIONS.items():
        value = values.get(key)
        if not isinstance(value, str) or value not in choices:
            raise ValueError(f"Controleer de instellingen van {name} ({key}).")
        result[key] = value
    for key in SCENE_TEXT:
        result[key] = text(values.get(key, ""), f"De invoer bij {name}")
    palette = values.get("palette", [])
    if not isinstance(palette, list) or any(
        not isinstance(c, str) or not re.fullmatch(r"#[a-fA-F0-9]{6}", c) for c in palette
    ):
        raise ValueError(f"Controleer het kleurenpalet van {name}.")
    result["palette"] = palette
    return result


def make_blueprint(cmd, previous=None, capture=None):
    """Persist only editable inputs. A duplicate inherits its design but gets its own ID."""
    specs = cmd.get("scene_specs")
    if not isinstance(specs, list) or not specs:
        raise ValueError("Voeg eerst een scène toe.")
    width, height = validate_dimensions(cmd["width"], cmd["height"])
    source = (previous or {}).get("scenes", [])
    used = set()
    scenes = []
    for i, spec in enumerate(specs, 1):
        if not isinstance(spec, dict):
            raise TypeError("Ongeldige scène.")
        index = spec.get("index")
        existing = source[index] if type(index) is int and 0 <= index < len(source) else {}
        scene = scene_spec(spec, i)
        sid = existing.get("id")
        if not sid or sid in used:
            sid = uuid.uuid4().hex
        used.add(sid)
        if capture and type(index) is int and "palette" not in spec and scene["source"] in ("web", "ai"):
            studio, draft, library = capture
            if not 0 <= index < len(draft["scenes"]):
                raise ValueError("De gekozen scène ontbreekt in de montage.")
            row = draft["scenes"][index]
            if row["file"] is not None:
                path = studio.source(row["file"], library[row["file"]])
                scene["palette"] = _palette(path, row, width, height)
        scenes.append({"id": sid, **scene})
    return {
        "width": width, "height": height,
        "voice": check_voice(cmd.get("voice", "")),
        "instructions": text(cmd.get("instructions", ""), "De stijlbeschrijving"),
        "publication": text(cmd.get("publication", ""), "De publicatie-instructies"),
        "finishing": text(cmd.get("finishing", ""), "De nabewerking"),
        **music_settings(cmd),
        "scenes": scenes,
    }


def materialize(blueprint):
    """Compute presentation and render settings from the same exact frame counts."""
    scenes = blueprint["scenes"]
    frames = sum(s["frames"] for s in scenes)
    sources = {s["source"] for s in scenes}
    mode = next(iter(sources)) if len(sources) == 1 and "custom" not in sources else "auto"
    return {
        **blueprint,
        "duration": frames // FPS if frames % FPS == 0 else frames / FPS,
        "mode": mode,
    }


def scene_source(studio, row, photo):
    if row.get("source") == "custom":
        return "custom"
    if row["file"] is not None:
        return "ai" if photo and photo.get("kind") == "ai" else "web"
    if "source" not in row:
        shots = studio.board["scenes"]
        uid = row["uid"]
        if 1 <= uid <= len(shots) and shots[uid - 1]["source"] == "custom":
            return "custom"
    return "graphic"


def _palette(path, row, width, height):
    with Image.open(path) as raw:
        raw.thumbnail((160, 160))
        image = ImageOps.exif_transpose(raw).convert("RGB")
    w, h = image.size
    cw, ch = max(1, min(w, round(h * width / height))), max(1, min(h, round(w * height / width)))
    x = max(0, min(w - cw, round(w * row["focus_x"] / 100 - cw / 2)))
    y = max(0, min(h - ch, round(h * row["focus_y"] / 100 - ch / 2)))
    colors = image.crop((x, y, x + cw, y + ch)).quantize(3).convert("RGB").getcolors()
    return [f"#{r:02x}{g:02x}{b:02x}" for _, (r, g, b) in sorted(colors, reverse=True)]
