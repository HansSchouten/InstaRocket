"""Editorial instructions and final copy for each independently planned scene."""

import json
import re

from instarocket.rendering.video import FPS


def prompt(project):
    template = project.get("blueprint")
    voice = project.get("voice", "")
    if template:
        directions = []
        for scene in template["scenes"]:
            row = {
                k: scene[k] for k in (
                    "name", "role", "layout", "source", "motion", "text_position",
                    "visual", "palette", "screen_mode", "kicker",
                ) if scene.get(k)
            }
            row["seconds"] = round(scene["frames"] / FPS, 3)
            if scene["screen_mode"] == "fixed":
                row.update(title=scene["title"], line=scene["line"])
            elif scene["screen_mode"] == "ai":
                row["onscreen"] = scene.get("onscreen", "")
            if voice:
                mode = row["voice_mode"] = scene["voice_mode"]
                if mode == "fixed":
                    row["speech"] = scene["speech"]
                elif mode == "ai":
                    row["narration"] = scene.get("narration", "")
            directions.append(row)
        data = {
            "style": template["instructions"],
            "publication": template["publication"],
            "scenes": directions,
        }
        direction = f"""Use exactly {len(directions)} scenes in the supplied order. Follow their
individual directions and timings, including fixed fields. Fill screen text or narration
only when its mode is ai. Return empty strings for fixed or disabled fields, which are
inserted locally. Creative direction: {json.dumps(data, ensure_ascii=False, separators=(",", ":"))}"""
    else:
        direction = f"""Choose the number, order, pace and purpose of the scenes to serve the brief.
Total exactly {round(project["duration"] * FPS)} frames at {FPS} fps. Each scene needs at
least 9 frames. Allow enough time to read and listen. Give each scene a short descriptive
name, role and individual layout. Use clean for no typography. Use text_position auto for
clean and countdown. Start with cut. Set palette to zero to three #RRGGBB colours.
Choose music to suit the brief, silent for no music. Use an empty string for unused fields."""
    language = "Dutch" if voice.startswith("nl_") else "English"
    speech = f"""Narrate in natural {language} with continuity between scenes. Allow about
1.75 spoken words per second and at most 400 characters per scene. Leave room for silence.
Write spoken lines only, no stage directions.""" if voice else ""
    return f"""{direction}
Follow the requested language, audience and visual identity. Write the shot direction in
visual for the editor. Plan each asset to match that direction and the space for typography.
Write concise screen titles (up to 43 characters) and supporting lines (up to 80) as needed.
{speech}
Follow publication instructions for the caption and hashtags. Keep hashtags in a separate
array. Avoid fabricated facts, claims, quotations and credits. No media has been verified yet."""


def _short(text, limit):
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    head = text[: limit - 1]
    return (head.rsplit(" ", 1)[0] or head) + "…"


def copy(shot, scene, voice):
    screen = "off" if scene["layout"] == "clean" else scene["screen_mode"]
    spoken = scene["voice_mode"] if voice else "off"
    for field, limit in (("title", 43), ("line", 80)):
        if screen == "ai":
            shot[field] = _short(shot.get(field, ""), limit)
        else:
            shot[field] = scene[field] if screen == "fixed" else ""
    if spoken == "ai":
        shot["narration"] = shot.get("narration", "").strip()[:400]
    else:
        shot["narration"] = scene["speech"] if spoken == "fixed" else ""
    shot["visual"] = shot.get("visual", "").strip()[:4000] or scene.get("visual", "")


def publication(board):
    tags = {}
    for item in board["hashtags"]:
        word = re.sub(r"\W", "", item)
        if word:
            tags.setdefault(word.casefold(), "#" + word)
    board.update(
        copy_origin="generated", caption=board["caption"].strip()[:6000],
        hashtags=list(tags.values()),
    )
