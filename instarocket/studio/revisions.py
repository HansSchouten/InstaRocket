"""Apply prompt-based changes to a snapshot, keeping the open montage intact."""

import json
from copy import deepcopy

from instarocket.diagnostics.log import Journal
from instarocket.generation import codex
from instarocket.projects import production_assets
from instarocket.rendering.layers import STYLE_KEYS, scene_spec
from instarocket.rendering.video import FPS
from instarocket.storage import digest, load, save, stamp
from instarocket.voice.catalog import DEFAULT_PIPER, VOICES

from .blueprint import OPTIONS
from .editor import validate

GLOBAL = {"width", "height", "caption", "hashtags", "voice", "background_music", "music_prompt", "finishing"}
MEDIA = {"photo", "search", "image", "custom"}
SHOT = set(STYLE_KEYS) | MEDIA | {"title", "line", "narration", "motion", "focus_x", "focus_y", "frames"}
SCHEMA = codex.obj(
    edits=codex.array(codex.obj(
        scene=codex.INT, field={"type": "string", "enum": sorted(GLOBAL | SHOT)}, value=codex.TEXT,
    )),
    moves=codex.array(codex.obj(scene=codex.INT, position=codex.INT)),
    additions=codex.array(codex.obj(
        position=codex.INT,
        copy_uid=codex.INT,
        fields=codex.array(codex.obj(field={"type": "string", "enum": sorted(SHOT)}, value=codex.TEXT)),
    )),
)


def _styled(studio, row):
    """Make inherited styling explicit so it survives a change of scene identity."""
    specs = (studio.project.get("blueprint") or {}).get("scenes")
    style = scene_spec(specs, row["uid"], row)
    return {k: v for k, v in style.items() if k in STYLE_KEYS} | row


def _instruction(studio, draft, library, prompt):
    context = {
        "seconds": sum(row["frames"] for row in draft["scenes"]) / FPS,
        "fps": FPS,
        "voices": list(VOICES),
        "project_files_for_custom_work": [path.as_posix() for path, _ in production_assets(studio.original)],
        "options": {k: sorted(v) for k, v in OPTIONS.items() if k in SHOT},
        "cut": draft | {"scenes": [_styled(studio, row) for row in draft["scenes"]]},
        "photos": [
            {"id": key, "title": v.get("title") or "", "source": v["kind"]}
            for key, v in library.items()
        ],
        "request": prompt,
    }
    return """Edit the video to satisfy the request. Preserve everything outside its scope.
Return edits, moves and additions as arrays. An unused array is empty.
Edits and moves refer to ORIGINAL scene positions starting at 1. Each edit supplies a
field and its complete new value as a string. For the entire video use scene=0 for
width and height (positive even pixels), caption, hashtags (space separated #tags), voice (voice id or empty to mute),
background_music ("true" or "false") or music_prompt (desired music for a new search,
empty for automatic selection). Toggling music preserves the track.
For moves, position is the FINAL 1-based position, or 0 to delete. For additions, use
the FINAL position, copy_uid of an original scene to duplicate or 0 for a new scene,
and fields containing the desired overrides. A copy starts from the original before edits.
Reserve each destination once. Other scenes flow around those slots in their original order.
A new scene needs a duration in frames (positive integer). Other defaults are centered
focus, no photo, empty text and narration, automatic motion. Total duration is the sum
of scene frames divided by fps. Match timing and narration to the requested result.
Any scene can use custom production, photos or graphics. Use one media field per change:
custom = full visual direction to build this shot from scratch in the production workspace,
photo = library id or empty to remove the image, search = web photo brief with relevant
links, image = image generation prompt. Focus coordinates are integer percentages.
Palette is a space-separated list of #RRGGBB colors. Match layout, screen_mode and
voice_mode to the intended result. Use title, line and kicker for the on-screen text.
When adding speech, choose a matching voice unless the request calls for a muted cut.
Use structured edits wherever they achieve the requested result. If anything needs
more, use scene=0 field=finishing for the remaining creative direction. A second
Codex workspace will actually implement it on the rendered cut, with Python,
FFmpeg, custom code, media research and other tools. This is open-ended: original
visuals, animations, overlays or sound design are just examples.
The workspace preserves the edited cut's dimensions, fps and duration. Set the
timeline here first and refer to its final timing in finishing. Pass the creative
request through even if none of the other fields fit. Supply only new directions:
existing instructions are retained, with later changes taking precedence. Send
an empty finishing value only if the user requests clearing all custom work.
Input: """ + json.dumps(context, ensure_ascii=False)


def _finish(draft, direction):
    previous = draft.get("finishing", "")
    draft["finishing"] = "\n\n".join(filter(None, (previous, direction))) if direction else ""


def _fields(target, edits, media, *, general=False):
    """Check all field assignments before starting any media work."""
    seen = set()
    for edit in edits:
        field, value = edit["field"], edit["value"]
        if (field not in (GLOBAL if general else SHOT) or field in seen
                or not isinstance(value, str) or "\x00" in value):
            raise ValueError("Ongeldige of dubbele wijziging ontvangen.")
        if field in MEDIA and seen & MEDIA:
            raise ValueError("Tegenstrijdige beeldkeuzes voor dezelfde scène.")
        seen.add(field)
        if field in {"focus_x", "focus_y", "frames", "width", "height"}:
            if not value.isdecimal():
                raise ValueError("Geef uitsnede en tijd in gehele getallen op.")
            value = int(value)
        elif field == "background_music":
            if value not in ("true", "false"):
                raise ValueError("Zet de achtergrondmuziek aan of uit.")
            value = value == "true"
        elif field == "palette":
            value = value.replace(",", " ").split()
        elif field == "finishing":
            _finish(target, value.strip())
            continue
        elif field in MEDIA:
            if field == "custom":
                target.update(source="custom", visual=value.strip(), file=None)
            elif field == "photo" and not value.strip():
                target.update(source="graphic", file=None)
            else:
                media[target["uid"]] = (field, value.strip())
            continue
        target[field] = value
    for mode, fields in (("screen_mode", {"title", "line", "kicker"}), ("voice_mode", {"narration"})):
        if mode not in seen and any(target[key].strip() for key in fields & seen):
            target[mode] = "fixed"
    if "music_prompt" in seen:
        target["music_track"] = ""
        if "background_music" not in seen:
            target["background_music"] = True
    return seen


def _proposal(studio, original, library, answer):
    """Resolve all edits on the frozen input, then lay out the resulting timeline once."""
    draft = deepcopy(original)
    rows = draft["scenes"]
    by_uid = {row["uid"]: row for row in original["scenes"]}
    uid = max(len(studio.board["scenes"]), max(by_uid, default=0))
    edits, media = {}, {}
    for edit in answer["edits"]:
        index = edit["scene"]
        if type(index) is not int or not 0 <= index <= len(rows):
            raise ValueError("De aanpassing verwijst naar een onbekende scène.")
        edits.setdefault(index, []).append(edit)
    changed = _fields(draft, edits.pop(0, []), media, general=True)
    narrated = set()
    for index, fields in edits.items():
        row = rows[index - 1]
        if "narration" in _fields(row, fields, media):
            narrated.add(row["uid"])

    remaining = dict(enumerate(rows, 1))
    slots = {}
    for move in answer.get("moves", []):
        origin, position = move["scene"], move["position"]
        if origin not in remaining or position in slots:
            raise ValueError("Controleer de te verplaatsen scènes en hun nieuwe posities.")
        row = remaining.pop(origin)
        if position:
            slots[position] = row
    for addition in answer.get("additions", []):
        position, source = addition["position"], addition["copy_uid"]
        if position in slots or (source and source not in by_uid):
            raise ValueError("Controleer de positie en bron van de nieuwe scène.")
        uid += 1
        row = deepcopy(_styled(studio, by_uid[source])) if source else {
            "file": None, "source": "graphic", "title": "", "line": "", "narration": "",
            "focus_x": 50, "focus_y": 50, "motion": "auto",
        }
        row["uid"] = uid
        if "narration" in _fields(row, addition["fields"], media):
            narrated.add(uid)
        if "frames" not in row:
            raise ValueError("De duur van de nieuwe scène ontbreekt.")
        slots[position] = row

    count = len(remaining) + len(slots)
    if not count or any(not 1 <= pos <= count for pos in slots):
        raise ValueError("Controleer de lengte en volgorde van de montage.")
    unchanged = iter(remaining.values())
    draft["scenes"] = [slots[i] if i in slots else next(unchanged) for i in range(1, count + 1)]
    if ("voice" not in changed and not draft.get("voice")
            and any(row["uid"] in narrated and row["narration"].strip() for row in draft["scenes"])):
        draft["voice"] = studio.project.get("voice") or DEFAULT_PIPER
    validate(draft, library, studio.board["scenes"])
    requests = {
        i: media[row["uid"]] for i, row in enumerate(draft["scenes"], 1) if row["uid"] in media
    }
    return draft, requests


def revise(studio, version, prompt, progress, *, snapshot=None, render_id=None):
    """Reuse the patch, resolved files and render for the same source and request."""
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("Beschrijf je wijziging.")
    if snapshot is not None and version != "draft":
        raise ValueError("Alleen een concept kan een tijdelijke montage bevatten.")
    prompt = prompt.strip()
    original = deepcopy(snapshot) if snapshot is not None else studio.draft_for(version)
    library = studio.library()
    validate(original, library, studio.board["scenes"])
    model = studio.project["model"]
    key = digest([SCHEMA, model, version, original, prompt])
    cache = studio.base / "revisions" / (key + ".json")
    tokens = 0
    if cache.is_file():
        answer = load(cache)
    else:
        progress("Codex past de gekozen montage aan")
        work = studio.base / "tasks" / stamp()
        work.mkdir(parents=True)
        log = Journal(work, model)
        log.event("run", action="revise", base_version=version, request=key)
        try:
            with log.track("Montage wijzigen met een prompt", ai=True):
                answer = codex.ask(log, _instruction(studio, original, library, prompt), SCHEMA)
                cache.parent.mkdir(exist_ok=True)
                save(cache, answer)
            log.event("finished", success=True)
            tokens = log.flush()["total_tokens"]
        except Exception as exc:
            log.event("finished", success=False, message=str(exc))
            log.flush()
            raise

    try:
        draft, requests = _proposal(studio, original, library, answer)
    except ValueError as exc:
        # A proposed patch may require a nonexistent asset or an unsupported
        # setting. Keep the validated source intact and delegate the whole edit.
        progress(f"Codex werkt de opdracht vrij uit. {exc}")
        draft, requests = deepcopy(original), {}
    resolved = answer.setdefault("resolved", {})
    missing = []
    for index, (action, brief) in requests.items():
        row = draft["scenes"][index - 1]
        slot = str(index)
        choice = brief if action == "photo" else resolved.get(slot)
        if choice in library:
            try:
                studio.source(choice, library[choice])
            except ValueError:
                pass  # The photo was removed locally. Repeat only this request.
            else:
                row.update(file=choice, source=library[choice]["kind"])
                continue
        if action == "photo" or not brief:
            choice = None
        elif slot not in resolved or choice is not None:
            try:
                found = studio.material(action, row["uid"], brief, progress, again=choice is not None)
            except (ValueError, RuntimeError) as exc:
                progress(f"Codex zoekt een andere oplossing voor scène {index}. {exc}")
                found = {}
            tokens += found.get("tokens") or 0
            choice = next((f for f in found.get("files", []) if f != row["file"]), None)
            resolved[slot] = choice
            save(cache, answer)
        if choice is None:
            missing.append(f"Scene {index} ({action}): {brief}")
        else:
            row.update(file=choice, source=studio.library()[choice]["kind"])
    if missing:
        _finish(draft, "Realize these missing visuals in the edited cut:\n" + "\n".join(missing)
                + "\nUse this request as context: " + prompt)
    elif draft == original:
        _finish(draft, prompt)
    result = studio.render_copy(draft, progress, base_version=version, prompt=prompt, render_id=render_id)
    tokens += result.get("tokens") or 0
    return {**result, "tokens": tokens, "cached": bool(result.get("cached")) and not tokens}
