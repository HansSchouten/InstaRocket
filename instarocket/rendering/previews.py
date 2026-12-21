"""Optional, append-only preview events. Also callable directly from a production folder."""

import argparse
import json
import math
import mimetypes
import subprocess
import sys
from pathlib import Path

INDEX = "preview/timeline.jsonl"


def instructions():
    return f"""The user can watch your work in the live editor. Share useful finished files as
they become available, including early designs, moving footage and audio mixes. From here:
python "{Path(__file__).resolve()}" FILE --start SECONDS [--duration SECONDS] [--offset SECONDS] [--label NAME]
Use a duration for stills. Audio replaces the mix in that interval. Video is silent unless
you add --with-audio. Offset trims the start of the source. Later updates take precedence
only where they overlap. Close files before sharing and prefer distinct filenames for revisions.
Add --shot when an interval represents a shot. You can also publish your evolving cut list
without media via the same command with --shots FILE.json instead of FILE, a JSON array
of {{"start":seconds,"duration":seconds,"label":"..."}}. All previews and markers are optional,
at any time and granularity, including the whole film. They never require a separate render
or approval. Use them from loops or scripts as convenient."""


def reset(root):
    try:
        (root / INDEX).unlink(missing_ok=True)
    except OSError:
        pass


def _append(root, entry):
    index = root / INDEX
    index.parent.mkdir(exist_ok=True)
    with index.open("a", encoding="utf-8") as file:
        file.write(json.dumps(entry, allow_nan=False) + "\n")


def _number(value):
    v = float(value)
    if not math.isfinite(v) or v < 0:
        raise ValueError("Invalid timeline position")
    return v


def _span(start, duration, label):
    start, duration = _number(start), _number(duration)
    if not duration:
        raise ValueError("Empty interval")
    return {"start": start, "end": _number(start + duration), "label": str(label)}


def _reference(root, name):
    path = (root / name).resolve()
    mime = mimetypes.guess_type(path.name)[0] or ""
    if not path.is_relative_to(root) or not path.is_file() or mime.split("/")[0] not in (
        "image", "audio", "video"
    ):
        raise ValueError("Expected media inside the production folder")
    info = path.stat()
    if not info.st_size:
        raise ValueError("Empty file")
    return path, mime, [info.st_mtime_ns, info.st_size]


def publish(root, path, *, start=0, duration=None, offset=0, label="", kind=None,
            with_audio=False, shot=False):
    """Reference existing media, without copying it or holding up a render on preview errors."""
    try:
        root = Path(root).resolve()
        source, mime, version = _reference(root, path)
        kind = kind or mime.split("/")[0]
        offset = _number(offset)
        if duration is None:
            if kind == "image":
                raise ValueError("Supply the display duration of the still")
            duration = float(subprocess.check_output([
                "ffprobe", "-v", "error", "-show_entries", "format=duration",
                "-of", "csv=p=0", source,
            ], timeout=15)) - offset
        _append(root, {
            **_span(start, duration, label), "offset": offset, "kind": kind,
            "file": source.relative_to(root).as_posix(), "version": version,
            "with_audio": with_audio, "shot": shot,
        })
        return True
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"Preview skipped: {exc}", file=sys.stderr)
        return False


def timeline(root, *, media=True):
    """An incomplete last line or a replaced file cannot invalidate earlier work."""
    root = root.resolve()
    try:
        lines = (root / INDEX).read_bytes().splitlines()
    except OSError:
        return [], []
    clips, shots = [], {}
    for line in lines:
        try:
            event = json.loads(line)
            if "shots" in event:
                items = [_span(s["start"], s["duration"], s.get("label", "")) for s in event["shots"]]
                shots = {s["start"]: s for s in items}
                continue
            start = _number(event["start"])
            span = _span(start, _number(event["end"]) - start, event.get("label", ""))
            if event.get("shot"):
                shots[start] = span
            if not media or event["kind"] not in ("image", "video", "audio"):
                continue
            path, _, version = _reference(root, event["file"])
            if event["version"] != version:
                continue
            clip = dict(span, path=path, offset=_number(event["offset"]), kind=event["kind"])
            clips.append(clip)
            if event.get("with_audio") and clip["kind"] == "video":
                clips.append(dict(clip, kind="audio"))
        except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError):
            continue
    return clips, sorted(shots.values(), key=lambda s: s["start"])


def main():
    parser = argparse.ArgumentParser(description="Publish an optional preview from the current production.")
    parser.add_argument("file", nargs="?")
    parser.add_argument("--start", type=float, default=0)
    parser.add_argument("--duration", type=float)
    parser.add_argument("--offset", type=float, default=0)
    parser.add_argument("--label", default="")
    parser.add_argument("--shot", action="store_true")
    parser.add_argument("--with-audio", action="store_true")
    parser.add_argument("--shots", type=Path)
    args = vars(parser.parse_args())
    root = Path.cwd()
    shots, file = args.pop("shots"), args.pop("file")
    if shots:
        entries = json.loads(shots.read_text(encoding="utf-8-sig"))
        for s in entries:
            _span(s["start"], s["duration"], s.get("label", ""))
        _append(root, {"shots": entries})
    if file:
        publish(root, file, **args)
    elif not shots:
        parser.error("Pass a media file or --shots")


if __name__ == "__main__":
    main()
