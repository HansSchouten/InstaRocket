"""Find shot boundaries in a visible span of a local video."""

import subprocess
from itertools import pairwise

import numpy as np

from instarocket.rendering.video import FPS, run


def _boundaries(frames):
    # A cut changes much more of the image than ordinary motion in nearby frames.
    change = np.abs(np.diff(frames, axis=0)).mean(axis=1)
    nearby = np.convolve(np.pad(change, 3), np.ones(7) / 7, mode="valid")
    cuts = set(np.flatnonzero(change > np.maximum(14, 3 * nearby)) + 1)

    # For a dissolve, compare the pictures on either side of a moving window
    # and discount sustained motion (such as a pan) before and after the change.
    radius = round(FPS * 0.4)
    gap = 2 * radius - 1
    if len(frames) > gap:
        distance = np.abs(frames[gap:] - frames[:-gap]).mean(axis=1)
        outside = np.pad(distance, gap, mode="edge")
        score = distance - (outside[:-2 * gap] + outside[2 * gap:]) / 2
        peaks = np.flatnonzero(score > 18)
        for i in peaks[np.argsort(-score[peaks])]:
            frame = i + radius
            if all(abs(frame - cut) > gap for cut in cuts):
                cuts.add(frame)
    return sorted(map(int, cuts))


def _sample(movie, start, end):
    try:
        raw = run(
            "ffmpeg", "-v", "error", "-nostdin", "-threads", "2", "-ss", f"{start / FPS:.9f}",
            "-i", movie, "-t", f"{(end - start) / FPS:.9f}", "-map", "0:v:0",
            "-vf", f"fps={FPS},scale=16:16:flags=area", "-pix_fmt", "rgb24",
            "-f", "rawvideo", "pipe:1",
        )
        return np.frombuffer(raw, dtype=np.uint8).reshape(-1, 16 * 16 * 3)
    except (OSError, RuntimeError, subprocess.SubprocessError, ValueError):
        return None


def detect(movie, start, end):
    """Scan in bounded batches with context across their edges, in source frames."""
    if start < 0 or end - start < 2:
        return []
    cuts = []
    batch = 60 * FPS
    for left in range(start, end, batch):
        right = min(end, left + batch)
        origin = max(start, left - FPS)
        frames = _sample(movie, origin, min(end, right + FPS))
        if frames is None or len(frames) < 2:
            break
        cuts.extend(origin + i for i in _boundaries(frames.astype(np.int16))
                    if left <= origin + i < right)
        if origin + len(frames) < right:
            break
    if not cuts:
        return []
    points = [start, *cuts, end]
    return [{"start": a / FPS, "end": b / FPS, "label": ""} for a, b in pairwise(points)]
