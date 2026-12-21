"""Play the matching render or mix only recordings already available for this draft."""

import subprocess
import wave
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

from instarocket.generation.music import track_path
from instarocket.rendering.layers import scene_spec
from instarocket.rendering.video import FPS
from instarocket.voice.mix import mix_audio
from instarocket.voice.synthesis import cached_speech

from .editor import soundtrack


def _track(root, draft):
    track = track_path(root, draft)
    if track is None or track.is_file():
        return track
    if draft.get("music_track") and root.parent.name == "posts":
        # A newly selected library track is copied into the post at render time.
        source = root.parent.parent / "assets" / "audio" / track.name
        if source.resolve() == source and source.is_file():
            return source
    return None


def _recording(path):
    return (path, path.stat().st_mtime_ns) if path else None


@lru_cache(maxsize=6)
def _mix(lengths, recordings, track):
    scenes = [{"frames": frames} for frames in lengths]
    paths = [item[0] if item else None for item in recordings]
    with TemporaryDirectory(prefix="instarocket-audio-") as directory:
        wav = mix_audio(sum(lengths) / FPS, scenes, paths, track[0] if track else None, Path(directory))
        return soundtrack(str(wav), wav.stat().st_mtime_ns)


def preview(studio, draft, movie=None):
    try:
        if movie is not None:
            return soundtrack(str(movie), Path(movie).stat().st_mtime_ns)
        rows = draft["scenes"]
        specs = (studio.project.get("blueprint") or {}).get("scenes")
        lines = [
            "" if scene_spec(specs, row["uid"], row).get("voice_mode") == "off"
            else row.get("narration", "")
            for row in rows
        ]
        voice = draft.get("voice", studio.project.get("voice", ""))
        clips = cached_speech(voice, lines, studio.original / "voiceovers")
        track = _track(studio.original, draft)
        if not rows or (not any(clips) and not track):
            return ""
        return _mix(tuple(row["frames"] for row in rows), tuple(map(_recording, clips)), _recording(track))
    except (OSError, EOFError, wave.Error, ValueError, RuntimeError, subprocess.TimeoutExpired):
        # A stale or unreadable recording must not block opening the editor.
        return ""
