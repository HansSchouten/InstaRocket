"""Adapters for the local VoxCPM2 binary and the isolated Chatterbox environment."""

import json
import os
import re
import subprocess
import textwrap
import wave
from pathlib import Path

from instarocket.storage import ROOT

VOX = ROOT / "models" / "voxcpm2"
CHATTER = ROOT / "models" / "chatterbox"
ENV = CHATTER / ".venv"
PYTHON = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
THREADS = min(os.cpu_count() or 1, 8)


def speech_parts(text, path):
    """Keep each model invocation within its context while retaining the whole passage."""
    chunk_size = 240
    parts = []
    for sentence in re.split(r"(?<=[.!?…])\s+", text):
        if parts and len(parts[-1]) + len(sentence) < chunk_size:
            parts[-1] += " " + sentence
        else:
            parts.extend(textwrap.wrap(sentence, width=chunk_size, break_on_hyphens=False))
    if len(parts) == 1:
        return [(text, path)]
    return [(part, path.with_suffix(f".{i}.wav")) for i, part in enumerate(parts)]


def join_speech(parts, path):
    """Concatenate PCM exactly, without changing speech speed or inserting pauses."""
    with wave.open(str(path), "wb") as target:
        for i, (_, part) in enumerate(parts):
            with wave.open(str(part), "rb") as source:
                if not i:
                    target.setparams(source.getparams())
                if source.getparams()[:3] != target.getparams()[:3] or not source.getnframes():
                    raise ValueError("De spraakfragmenten hebben een ongeldig of wisselend formaat.")
                target.writeframesraw(source.readframes(source.getnframes()))


def _run(model, args, *, data=None, timeout=900):
    try:
        result = subprocess.run(
            args,
            check=False,
            input=data,
            stdin=subprocess.DEVNULL if data is None else None,
            capture_output=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            timeout=timeout,
            cwd=ROOT,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            f"{model} heeft te lang over de spreektekst gedaan."
        ) from exc
    except OSError as exc:
        raise RuntimeError(f"Kan {model} niet starten. Controleer {args[0]}.") from exc
    if result.returncode:
        reason = result.stderr.decode("utf-8", "replace").strip().splitlines()
        detail = reason[-1][:250] if reason else f"foutcode {result.returncode}"
        raise RuntimeError(f"Spraaksynthese met {model} mislukt. {detail}")
    return result


def vox_time(log):
    # llama-tts reports its own synthesis interval, excluding startup and file I/O.
    match = re.search(rb"timings: prompt eval .*?= total ([0-9.]+)s", log)
    return float(match[1]) if match else None


def voxcpm2(reference, text, path):
    model = VOX / "VoxCPM2-Q8_0.gguf"
    projector = VOX / "mmproj-VoxCPM2-BF16.gguf"
    for file in (model, projector, reference):
        if not file.is_file():
            raise ValueError(f"VoxCPM2 mist het bestand {file}.")
    result = _run(
        "VoxCPM2",
        [
            VOX / "bin" / "llama-tts.exe",
            "-m",
            model,
            "--mmproj",
            projector,
            "-ngl",
            "0",
            "-t",
            str(THREADS),
            "-tb",
            str(THREADS),
            "-c",
            "1024",
            "--tts-speaker-file",
            reference,
            "--no-escape",
            "-p",
            text,
            "-o",
            path,
            "--perf",
        ],
    )
    return vox_time(result.stderr + result.stdout)


def chatterbox(jobs):
    if not PYTHON.is_file() or not (CHATTER / "conds.pt").is_file():
        raise ValueError(
            "Controleer de modelbestanden in models/chatterbox en de Python-omgeving in models/chatterbox/.venv."
        )
    data = {"model": str(CHATTER), "threads": THREADS, "jobs": jobs}
    result = _run(
        "Chatterbox",
        [PYTHON, "-I", "-X", "utf8", Path(__file__).with_name("chatterbox_worker.py")],
        data=json.dumps(data, default=str).encode(),
        timeout=120 + 900 * len(jobs),
    )
    return json.loads(result.stdout)
