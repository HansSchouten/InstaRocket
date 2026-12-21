"""Editorial instructions and final copy for each independently planned scene."""

import json

from instarocket.rendering.video import FPS


def prompt(project):
    template = project.get("blueprint") or {}
    mode = project.get("mode", "auto")
    sources = "Choose how to make the video."
    if not template and mode != "auto":
        sources = f"Use the selected media preference ({mode}) unless the brief asks for a different approach."
    if template:
        directions = {
            "style": template.get("instructions", ""),
            "publication": template.get("publication", ""),
            "scenes": [
                {"template_index": i, **{k: v for k, v in scene.items() if k != "id" and v}}
                for i, scene in enumerate(template["scenes"], 1)
            ],
        }
        sources += f"""
Use the blueprint as the default. Preserve its order, timing, media choices, fixed copy
and settings unless the user asks for changes. You can add, remove, reorder, split or
replace scenes as needed. Reference the original template_index, or use 0 for new scenes.
A null style inherits the original settings. Null text or narration keeps fixed copy,
otherwise leaves that layer empty. To clear fixed copy explicitly, use empty strings.
Blueprint: {json.dumps(directions, ensure_ascii=False, separators=(",", ":"))}"""
    requested = project.get("finishing") or template.get("finishing", "")
    if requested:
        sources += f"""
These directions already go to production. Return empty finishing to keep them, or the
complete revised directions if a change is needed: {json.dumps(requested, ensure_ascii=False)}"""
    sources += """
When a voice is enabled or requested, write natural narration timed to the scene and requested
pace. It can flow across cuts. Use null for silence."""
    return f"""{sources}
The production worker can build the entire film from scratch. Choose the most effective
approach for the brief, including one continuous shot. Choose media.source custom for
work the production worker should create. Describe each shot in visual. Give the
worker a concrete production direction in finishing. It receives
the brief and timed scenes, can write code, fetch media and data, render assets and design
sound. Custom scenes use a blank canvas until that work runs. No placeholder photos needed.
Use graphic for a simple colour background. Only request web for an actual photo (query
and alternative), or ai for a generated still (standalone image_prompt). Use null style
when no built-in treatment is needed. Palette uses #RRGGBB colours. Set text to null
unless a built-in overlay is useful. Leave finishing empty when the base edit suffices.
Use {round(project["duration"] * FPS)} frames at {FPS} fps. Return duration_override_frames
as 0 unless the brief explicitly changes the total duration, then give the new total in
frames. Allocate positive frame counts matching the total.
Follow the requested language and publication directions. Caption and hashtags may be
empty. Research factual material and named sources when relevant. Do not invent credits."""


def copy(shot, scene):
    """Resolve optional copy while preserving inherited fixed lines on untouched scenes."""
    overlay = shot.pop("text")
    if overlay is None:
        if scene.get("screen_mode") != "fixed":
            scene["screen_mode"] = "off"
        overlay = {key: scene.get(key, "") for key in ("kicker", "title", "line")}
    else:
        if not any(overlay.values()):
            scene["screen_mode"] = "off"
        elif scene.get("screen_mode") == "fixed":
            scene.update(overlay)
        else:
            scene["screen_mode"] = "ai"
    scene["kicker"] = overlay["kicker"]
    shot.update(title=overlay["title"].strip(), line=overlay["line"].strip())
    speech = shot.get("narration")
    if scene.get("voice_mode") == "fixed" and speech != "":
        if speech is not None:
            scene["speech"] = speech
        speech = scene["speech"]
    else:
        scene["voice_mode"] = "ai" if speech else "off"
    shot["narration"] = (speech or "").strip()
    shot["visual"] = shot.get("visual", "").strip() or scene.get("visual", "")


def publication(board):
    tags = [item.strip().lstrip("#") for item in board["hashtags"]]
    board.update(
        copy_origin="generated", caption=board["caption"].strip(),
        hashtags=["#" + tag for tag in tags if tag],
    )
