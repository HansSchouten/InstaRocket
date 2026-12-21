"""Adapters for the local VoxCPM2 binary and the isolated Chatterbox environment."""

import json
import os
import re
import subprocess
from pathlib import Path

from instarocket.storage import ROOT

VOX = ROOT / "models" / "voxcpm2"
CHATTER = ROOT / "models" / "chatterbox"
ENV = ROOT / ".venv-chatterbox"
PYTHON = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
THREADS = min(os.cpu_count() or 1, 8)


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
            "-n",
            "400",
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
            "Chatterbox vereist .venv-chatterbox en de bestanden in models/chatterbox."
        )
    data = {"model": str(CHATTER), "threads": THREADS, "jobs": jobs}
    result = _run(
        "Chatterbox",
        [PYTHON, "-I", "-X", "utf8", Path(__file__).with_name("chatterbox_worker.py")],
        data=json.dumps(data, default=str).encode(),
        timeout=120 + 900 * len(jobs),
    )
    return json.loads(result.stdout)
