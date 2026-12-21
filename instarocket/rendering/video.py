"""Canvas validation, shared frame boundaries and the FFmpeg subprocess runner."""

import subprocess
import tempfile
from threading import Timer

FPS = 30
W, H = 1080, 1920


def validate_dimensions(width, height):
    """Validate a square-pixel canvas suitable for H.264 with 4:2:0 chroma."""
    if not all(type(v) is int and v > 0 and v % 2 == 0 for v in (width, height)):
        raise ValueError("Kies voor breedte en hoogte een positief, even aantal pixels.")
    return width, height


def run(*args, timeout=600):
    result = subprocess.run(
        [str(x) for x in args],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=timeout,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(f"{args[0]}: " + result.stderr.decode("utf-8", "replace")[-2000:])
    return result.stdout


def encode(*args, on_frame, timeout):
    """Report frames from FFmpeg on the worker thread, separate from errors."""
    command = ["ffmpeg", "-v", "error", "-nostdin", "-nostats", "-progress", "pipe:1", *map(str, args)]
    with tempfile.TemporaryFile() as errors, subprocess.Popen(
        command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=errors,
    ) as process:
        timer = Timer(timeout, process.kill)
        timer.start()
        try:
            for line in process.stdout:
                if line.startswith(b"frame="):
                    on_frame(int(line[6:]))
            if process.wait():
                errors.seek(0)
                detail = errors.read().decode("utf-8", "replace")[-2000:]
                raise RuntimeError("ffmpeg: " + (detail or "Het renderen is onderbroken."))
        finally:
            timer.cancel()
            if process.poll() is None:
                process.kill()


def frame_cuts(scenes, duration):
    """Return shared video and narration boundaries in output frames."""
    count = len(scenes)
    if not count:
        raise ValueError("Er ontbreken scènes op de tijdlijn.")
    total = round(duration * FPS)
    if total < count:
        raise ValueError("Elke scène heeft minimaal één frame nodig.")
    if all("frames" in scene for scene in scenes):
        cuts = [0]
        for scene in scenes:
            if type(scene["frames"]) is not int or scene["frames"] < 1:
                raise ValueError("Elke scène heeft minimaal één frame nodig.")
            cuts.append(cuts[-1] + scene["frames"])
        if cuts[-1] != total:
            raise ValueError("De totale duur wijkt af van de som van de scèneduren.")
        return cuts
    return [round(i * total / count) for i in range(count + 1)]
