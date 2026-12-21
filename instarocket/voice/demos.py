"""Pre-record the voice picker samples. Browsing them never starts a TTS engine."""

import base64
import json
import wave
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from instarocket.rendering.video import run
from instarocket.storage import ROOT, load, save

from . import local
from .catalog import CHATTERBOX, PIPER, VOICES, reference, signature
from .synthesis import LOCK, engine

TEXTS = {"en": "Hi there, how can I help?", "nl": "Hallo daar, hoe kan ik helpen?"}


def demo_path(name):
    return ROOT / "models" / VOICES[name].model.lower() / "demos" / f"{name}.json"


def demo_text(name):
    return TEXTS[name.split("_", 1)[0]]


def record(name, path):
    """Time text-to-samples only, never model loading, disk writes or MP3 encoding."""
    text = demo_text(name)
    if name == CHATTERBOX:
        return local.chatterbox([(text, path)])[0]
    if name not in PIPER:
        return local.voxcpm2(reference(name), text, path)
    voice = engine(name)
    start = perf_counter()
    chunks = list(voice.synthesize(text))
    seconds = perf_counter() - start
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1, 2, voice.config.sample_rate, 0, "NONE", ""))
        for chunk in chunks:
            stream.writeframes(chunk.audio_int16_bytes)
    return seconds


def store_demo(name, path, seconds):
    if not seconds or seconds <= 0:
        raise ValueError(f"Geen geldige synthesetijd ontvangen voor {name}.")
    mp3 = run(
        "ffmpeg",
        "-v",
        "error",
        "-nostdin",
        "-i",
        path,
        "-map_metadata",
        "-1",
        "-c:a",
        "libmp3lame",
        "-b:a",
        "80k",
        "-f",
        "mp3",
        "-",
    )
    target = demo_path(name)
    target.parent.mkdir(parents=True, exist_ok=True)
    save(
        target,
        {
            "text": demo_text(name),
            "signature": signature(name),
            "seconds": round(seconds, 4),
            "demo": "data:audio/mpeg;base64," + base64.b64encode(mp3).decode("ascii"),
        },
    )


@lru_cache(maxsize=64)
def _read_demo(path, modified):
    return load(path)


def demo(name):
    path = demo_path(name)
    try:
        data = _read_demo(path, path.stat().st_mtime_ns)
        if data["text"] == demo_text(name) and data["signature"] == signature(name):
            return {"seconds": data["seconds"], "demo": data["demo"]}
    except (OSError, KeyError, TypeError, json.JSONDecodeError):
        pass
    return {"seconds": None, "demo": ""}


def voice_options():
    options = []
    for name, voice in VOICES.items():
        if voice.model == "VoxCPM2" and not reference(name).is_file():
            continue
        if name == CHATTERBOX and not (local.CHATTER / "conds.pt").is_file():
            continue
        options.append({"id": name, **voice._asdict(), **demo(name)})
    return options


def prepare(names, *, refresh=False):
    with LOCK, TemporaryDirectory() as folder:
        for name in names:
            if not refresh and demo(name)["demo"]:
                continue
            path = Path(folder) / f"{name}.wav"
            seconds = record(name, path)
            store_demo(name, path, seconds)
            print(f"{name}  {seconds:.3f} s", flush=True)
