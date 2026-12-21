"""Local speech with a per-post cache and an optional Codex script for an existing edit."""

import hashlib
import json
import threading
import wave
from collections import Counter
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

import requests

from instarocket.diagnostics.log import Journal
from instarocket.rendering.video import FPS
from instarocket.storage import ROOT, digest, load, save, stamp

from . import local
from .catalog import CHATTERBOX, PIPER, VOICES, reference, signature

MODELS = ROOT / "models" / "piper"
REVISION = "496a42ec36e99a5b544de784a102fbbb35b9967d"
LOCK = threading.RLock()


def check_voice(name):
    if name and name not in VOICES:
        raise ValueError("Onbekende stem. Kies een stem in de voice-overkiezer.")
    return name or ""


def install(name):
    if name not in PIPER:
        raise ValueError("Kies een Piper-stem.")
    lang, speaker, quality = name.split("-")
    base = f"https://huggingface.co/rhasspy/piper-voices/resolve/{REVISION}/{lang[:2]}/{lang}/{speaker}/{quality}/"
    folder = MODELS / name
    folder.mkdir(parents=True, exist_ok=True)
    for filename in (name + ".onnx.json", "MODEL_CARD", name + ".onnx"):
        target = folder / filename
        if target.is_file() and target.stat().st_size:
            continue
        with NamedTemporaryFile(dir=folder, delete=False) as tmp:
            path = Path(tmp.name)
        try:
            with requests.get(base + filename, stream=True, timeout=(12, 90)) as response:
                response.raise_for_status()
                with path.open("wb") as file:
                    for part in response.iter_content(chunk_size=512 * 1024):
                        file.write(part)
            if filename.endswith(".onnx"):
                with path.open("rb") as file:
                    if hashlib.file_digest(file, "sha256").hexdigest() != PIPER[name]:
                        raise ValueError("Download van het stemmodel is onvolledig.")
            elif filename.endswith(".json"):
                load(path)
            path.replace(target)
        finally:
            path.unlink(missing_ok=True)
    return folder / (name + ".onnx")


@lru_cache(maxsize=2)
def engine(name):
    from piper_tts import PiperVoice

    return PiperVoice.load(install(name))


def speak(name, text, *, cache: Path):
    return _speak_many(name, [text], cache=cache)[0]


def _speech_paths(name, lines, cache):
    identity = signature(name)
    return {
        line: cache / (hashlib.sha256((identity + line).encode()).hexdigest() + ".wav")
        for line in lines if line
    }


def cached_speech(name, lines, cache):
    """Return one existing recording or None per scene, without starting a speech model."""
    lines = [" ".join((line or "").split()) for line in lines]
    if name not in VOICES or not cache.is_dir():
        return [None] * len(lines)
    try:
        paths = _speech_paths(name, lines, cache)
    except (OSError, ValueError):
        return [None] * len(lines)
    return [paths[line] if line and paths[line].is_file() else None for line in lines]


def _speak_many(name, lines, *, cache: Path, on_synthesis=None):
    """Render distinct cache misses together so Chatterbox loads once for a whole post."""
    lines = [" ".join(line.split()) for line in lines]
    if not check_voice(name) or not all(lines):
        raise ValueError("Kies een stem en geef een spreektekst op.")
    paths = _speech_paths(name, lines, cache)
    with LOCK:
        cache.mkdir(parents=True, exist_ok=True)
        counts = Counter(lines)
        missing = [line for line, path in paths.items() if not path.is_file()]
        done = len(lines) - sum(counts[line] for line in missing)
        if done and on_synthesis:
            on_synthesis(done)
        if missing:
            with TemporaryDirectory(dir=cache) as folder:
                jobs = [(line, Path(folder) / paths[line].name) for line in missing]
                if name not in PIPER:
                    parts = {line: local.speech_parts(line, path) for line, path in jobs}
                if name == CHATTERBOX:
                    local.chatterbox([part for group in parts.values() for part in group])
                for line, path in jobs:
                    if name in PIPER:
                        with wave.open(str(path), "wb") as stream:
                            engine(name).synthesize_wav(line, stream)
                    else:
                        if name != CHATTERBOX:
                            for text, part in parts[line]:
                                local.voxcpm2(reference(name), text, part)
                        if len(parts[line]) > 1:
                            local.join_speech(parts[line], path)
                    with wave.open(str(path), "rb") as stream:
                        if stream.getnchannels() != 1 or stream.getsampwidth() != 2:
                            raise ValueError("De stem moet mono 16-bit WAV opleveren.")
                        if stream.getnframes() < 1000:
                            raise ValueError("Geen hoorbare spraak. Controleer de tekst.")
                    path.replace(paths[line])
                    done += counts[line]
                    if on_synthesis:
                        on_synthesis(done)
    return [paths[line] for line in lines]


def mix_voiceover(log, project, scenes, music, work, *, cache: Path):
    from .mix import mix_audio

    voice = check_voice(project.get("voice", ""))
    if not voice:
        return music
    narration = [s.get("narration", "").strip() for s in scenes]
    spoken = [line for line in narration if line]

    def recorded(done):
        status = f"Voice-over ({done}/{len(spoken)})"
        log.event("progress", message=status, status=status)

    with log.track("Lokale voice-over en muziekmix", status=f"Voice-over (0/{len(spoken)})"):
        clips = iter(_speak_many(voice, spoken, cache=cache, on_synthesis=recorded))
        paths = [next(clips) if line else None for line in narration]
        lines = []
        for i, line in enumerate(narration, 1):
            lines.append(f"{i:02} · {line}")
            log.event("speech", voice=voice, scene=i, text=line)
        (log.root / "voiceover.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        log.event("progress", message="Voice-over en muziek mixen", status="Audiomix")
        return mix_audio(project["duration"], scenes, paths, music, work)


def script(studio, draft, direction, progress, again=False):
    from instarocket.generation import codex

    if not isinstance(direction, str):
        raise ValueError("Geef de regie als tekst op.")
    from instarocket.rendering.layers import scene_spec

    specs = (studio.project.get("blueprint") or {}).get("scenes", [])
    shots = []
    for row in draft["scenes"]:
        spec = scene_spec(specs, row["uid"], row)
        mode = spec.get("voice_mode", "ai")
        shots.append({
            "title": row["title"], "line": row["line"],
            "direction": spec.get("narration", ""),
            "seconds": round(row["frames"] / FPS, 3),
            "voice_mode": mode,
            "current": row.get("narration", ""),
        })
    language = {"en": "English", "nl": "Dutch"}.get(
        draft.get("voice", "").partition("_")[0], "the language of the brief"
    )
    prompt = (
        f"Write a naturally flowing voiceover in the requested language, defaulting to {language}. "
        "Return one string per shot in order. Follow explicit instructions even where they "
        "change previous choices. For unchanged fixed or silent shots preserve the current text. "
        "Shape the narrative to the duration in seconds of each shot and the requested pace. "
        "Use the available time to develop the story with relevant details and smooth transitions. "
        "Follow the creative brief and scene directions. Keep factual claims accurate. "
        + json.dumps(
            {"brief": studio.project.get("prompt", ""), "direction": direction, "shots": shots},
            ensure_ascii=False,
        )
    )
    path = studio.base / "scripts" / (digest([studio.project["model"], prompt]) + ".json")
    if path.is_file() and not again:
        return {"lines": load(path), "tokens": 0, "cached": True}
    root = studio.base / "tasks" / stamp()
    root.mkdir(parents=True)
    log = Journal(root, studio.project["model"])
    save(root / "project.json", studio.project)
    progress("Codex schrijft de voice-over")
    with log.track("Voice-over schrijven", ai=True):
        response = codex.ask(log, prompt, codex.obj(lines=codex.array(codex.TEXT)))
        lines = [s.strip() for s in response["lines"]]
        if len(lines) != len(shots):
            raise ValueError("Het aantal spreekteksten komt niet overeen met het aantal scènes.")
        path.parent.mkdir(exist_ok=True)
        save(path, lines)
    log.event("finished", success=True)
    return {"lines": lines, "tokens": log.flush()["total_tokens"]}
