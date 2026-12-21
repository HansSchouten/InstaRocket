"""Local voice variants of an immutable, already rendered video."""

import shutil

from instarocket.diagnostics.log import Journal
from instarocket.rendering.render import verify
from instarocket.rendering.video import FPS, run
from instarocket.storage import load, save, stamp
from instarocket.voice.catalog import VOICES
from instarocket.voice.synthesis import mix_voiceover

from .editor import complete_version, inside


def voice_jobs(studio, title, owner_id, cmd):
    version = cmd["version"]
    studio.version(version)
    voices = cmd.get("voices")
    if not isinstance(voices, list) or not voices or any(
        not isinstance(v, str) or v not in VOICES for v in voices
    ):
        raise ValueError("Kies een of meer lokale stemmen.")
    if not any(row["narration"] for row in _speech_rows(studio.draft_for(version))):
        raise ValueError("Deze versie bevat geen spreektekst.")
    return [
        {
            "id": f"{cmd['id']}-{i}", "project_id": owner_id, "project": studio.name,
            "title": title, "action": "revoice", "version": version, "voice": voice,
        }
        for i, voice in enumerate(dict.fromkeys(voices))
    ]


def _speech_rows(draft):
    return [
        {"frames": row["frames"], "narration": "" if row.get("voice_mode") == "off"
         else row.get("narration", "").strip()}
        for row in draft["scenes"]
    ]


def _timed_rows(path, rows):
    """Keep authored pauses and align sentences with existing on-screen captions."""
    if not path.is_file():
        return rows
    total = sum(row["frames"] for row in rows)
    cursor, timed = 0, []
    for cue in load(path):
        start, end = cue["start_frame"], cue["end_frame"]
        if not (type(start) is int and type(end) is int and cursor <= start < end <= total):
            raise ValueError("De opgeslagen spreektijden passen niet bij de bronvideo.")
        if start > cursor:
            timed.append({"frames": start - cursor, "narration": ""})
        timed.append({"frames": end - start, "narration": cue["text"]})
        cursor = end
    if cursor < total:
        timed.append({"frames": total - cursor, "narration": ""})
    def script(parts):
        return " ".join(" ".join(row["narration"] for row in parts).split())
    return timed if script(timed) == script(rows) else rows


def _mux(source, speech, bed, target, duration):
    inputs = ["-i", source, "-i", speech]
    if bed:
        inputs += ["-i", bed]
        audio = "[1:a][2:a]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.93:level=false:latency=true"
    else:
        audio = f"[1:a]afade=t=out:st={max(0, duration - .1)}:d=0.1"
    run(
        "ffmpeg", "-v", "error", "-nostdin", *inputs,
        "-filter_complex", audio + "[mix]", "-map", "0:v:0", "-map", "[mix]",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-ac", 2, "-ar", 48000,
        "-movflags", "+faststart", target, timeout=max(600, duration * 2),
    )


def render_voice(studio, version, voice):
    source = studio.version(version)
    draft = studio.draft_for(version) | {"voice": voice}
    project = load(source / "project.json") | {"voice": voice}
    rows = _speech_rows(draft)
    duration = sum(row["frames"] for row in rows) / FPS
    project["duration"] = duration
    # A variant of a variant still uses the original background, never its mixed speech.
    ready = load(source / "ready.json") if version != "original" else {}
    audio_source = ready.get("audio_source", version)
    stems = studio.version(audio_source) / "finishing"
    bed = stems / "background.wav"
    folder = studio.base / "renders" / stamp()
    folder.mkdir(parents=True)
    log = Journal(folder, project["model"])
    log.event("run", action="revoice", base_version=version, voice=voice)
    try:
        save(folder / "draft.json", draft)
        save(folder / "project.json", project)
        rows = _timed_rows(stems / "narration.json", rows)
        music = None
        if not bed.is_file() and project.get("music"):
            music = inside(studio.original / project["music"], studio.original)
        if not bed.is_file() and (project.get("finishing") or project.get("music_direction")):
            log.event("warning", message="Geen apart achtergrondspoor. Alleen de opgeslagen muziek wordt hergebruikt.")
        speech = mix_voiceover(log, project, rows, music, folder, cache=studio.original / "voiceovers")
        with log.track("Bestaand videospoor met nieuwe stem combineren", status="Samenvoegen"):
            target = folder / "reel.mp4"
            _mux(source / "reel.mp4", speech, bed if bed.is_file() else None, target, duration)
            for name in ("cover.jpg", "montage.json", "post.txt", "caption.txt", "hashtags.txt", "credits.txt"):
                if (source / name).is_file():
                    shutil.copyfile(source / name, folder / name)
        with log.track("Beeld en geluid controleren", status="Eindcontrole"):
            save(log.debug / "ffprobe.json", verify(target, duration, draft["width"], draft["height"]))
        return complete_version(log, draft, base_version=version, audio_source=audio_source)
    except Exception as exc:
        log.event("finished", success=False, message=str(exc))
        raise
