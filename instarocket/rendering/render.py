"""Frame-accurate editing, high-resolution camera moves and responsive typography."""

import json
import tempfile
from pathlib import Path

from instarocket.storage import save

from .layers import digits, graphic, overlay, scene_spec
from .sound import score
from .video import FPS, H, W, frame_cuts, run, validate_dimensions


def camera(scene, frames, width=W, height=H):
    # Crop around the selected focal point, then move in 4:4:4 at 3x output resolution.
    x, y = [max(0.0, min(1.0, scene.get(k, 50) / 100)) for k in ("focus_x", "focus_y")]
    i = scene["uid"] - 1
    u = f"on/{frames - 1}"
    p = f"(0.55*{u}+0.45*(1-cos(PI*{u}))/2)"
    z = [
        f"1.16-0.15*{p}",
        f"1.02+0.14*{p}",
        f"1+0.19*{p}",
        f"1.125-0.11*{p}",
        f"1.01+0.13*{p}",
        f"1.19-0.14*{p}",
    ][i % 6]
    fx = [f"{x}", f"{x}", f"{x}", f"0.88-0.69*{p}", f"0.18+0.60*{p}", f"0.83-0.64*{p}"][i % 6]
    fy = [f"{y}", f"1-{p}", f"{y}", f"{y}", f"{y}", f"{y}"][i % 6]
    motion = scene.get("motion", "auto")
    if motion in {"still", "in", "out"}:
        z = {"still": "1", "in": f"1+0.15*{p}", "out": f"1.15-0.15*{p}"}[motion]
        fx, fy = str(x), str(y)
    return (
        f"crop=w='min(iw,ih*{width}/{height})':h='min(ih,iw*{height}/{width})':"
        f"x='clip(iw*{x}-ow/2,0,iw-ow)':y='clip(ih*{y}-oh/2,0,ih-oh)',"
        f"scale={3 * width}:{3 * height}:flags=bicubic,format=yuv444p,"
        f"zoompan=z='{z}':x='(iw-iw/zoom)*({fx})':y='(ih-ih/zoom)*({fy})':"
        f"d={frames}:s={width}x{height}:fps={FPS},setsar=1"
    )


def video_chunk(root, work, scenes, cuts, indices, width, height, specs, plan):
    """Keep FFmpeg's input count, filter memory and command line bounded."""
    # Reuse the preceding shot as pre-roll when a dissolve crosses a batch boundary.
    # The trim at the end removes it so the overlap never changes the timeline.
    start_frame = cuts[indices.start]
    if indices.start and specs[indices.start]["transition"] != "cut":
        indices = range(indices.start - 1, indices.stop)
    graph, inputs, counters = [], [], []
    for j, i in enumerate(indices):
        scene = scenes[i]
        length = cuts[i + 1] - cuts[i]
        overlap = 0
        if i + 1 < indices.stop and specs[i + 1]["transition"] != "cut":
            overlap = min(10, length // 4, (cuts[i + 2] - cuts[i + 1]) // 4)
        frames = length + overlap
        layer = work / f"{i:02}.png"
        photo = scene.get("photo")
        src = root / "assets" / photo["file"] if photo else None
        row = scene | {
            "uid": scene.get("uid", i + 1),
            "frames": length,
            "file": photo["file"] if photo else None,
        }
        title, countdown = overlay(specs[i], row, width, height, src is not None)
        title.save(layer)
        if src is None:
            src = work / f"base-{i}.png"
            graphic((width, height), specs[i].get("palette")).save(src)
        inputs += [
            "-threads",
            "1",
            "-i",
            src,
            "-threads",
            "1",
            "-loop",
            "1",
            "-framerate",
            FPS,
            "-t",
            f"{(frames + 2) / FPS:.6f}",
            "-i",
            layer,
        ]
        target = f"dialbase{i}" if countdown else f"v{i}"
        graph += [
            f"[{2 * j}:v]{camera(row, frames, width, height)}[cam{i}]",
            f"[{2 * j + 1}:v]format=rgba[txt{i}]",
            (
                f"[cam{i}][txt{i}]overlay=shortest=1:"
                f"format=yuv444,format=yuv444p,settb=1/{FPS},setpts=N,fps={FPS}[{target}]"
            ),
        ]
        if countdown:
            channel = 2 * len(indices) + len(counters)
            # Keep one tiny PNG per second. Trim after conversion to the timeline rate
            # so a fractional first second also counts down at the right boundary.
            count = (length + FPS - 1) // FPS
            for n in range(count):
                digits(width, height, str(count - n)).save(work / f"counter-{i}-{n}.png")
            counters.append(work / f"counter-{i}-%d.png")
            graph += [
                f"[{channel}:v]fps={FPS},trim=start_frame={count * FPS - length},"
                f"setpts=PTS-STARTPTS[digits{i}]",
                f"[dialbase{i}][digits{i}]overlay=x=(W-w)/2:y=H*0.377-h/2:"
                f"format=yuv444,format=yuv444p,settb=1/{FPS},setpts=N,fps={FPS}[v{i}]",
            ]
        transition = specs[i]["transition"] if i else "open"
        if j:
            prev = f"v{i - 1}" if j == 1 else f"cut{i - 1}"
            if transition == "cut":
                # A following xfade requires an explicit constant rate after concat.
                join = f"concat=n=2:v=1:a=0,fps={FPS}"
            else:
                offset = cuts[i] - cuts[indices.start]
                join = (
                    f"xfade=transition={transition}:duration={previous_overlap / FPS:.7f}:"
                    f"offset={offset / FPS:.7f}"
                )
            graph.append(f"[{prev}][v{i}]{join}[cut{i}]")
        previous_overlap = overlap
        if cuts[i] < start_frame:
            continue
        plan.append(
            {
                "frame": cuts[i],
                "uid": row["uid"],
                "frames": length,
                "motion": scene.get("motion", "auto"),
                "seconds": round(cuts[i] / FPS, 3),
                "transition": transition,
                "title": scene["title"],
                "line": scene["line"],
                "source": scene["source"],
                "file": row["file"],
                **({"text_position": scene["text_position"]} if scene.get("text_position") else {}),
            }
        )
    video = f"v{indices.start}" if len(indices) == 1 else f"cut{indices.stop - 1}"
    total = cuts[indices.stop] - start_frame
    skip = start_frame - cuts[indices.start]
    graph.append(
        f"[{video}]tpad=stop_mode=clone:stop_duration=0.2,"
        f"trim=start_frame={skip}:end_frame={skip + total},setpts=PTS-STARTPTS"
        ",format=yuv420p[out]"
    )
    for pattern in counters:
        inputs += ["-threads", 1, "-framerate", 1, "-i", pattern]
    filters = work / "montage.ffscript"
    filters.write_text(";\n".join(graph), encoding="ascii")
    target = work / f"part-{start_frame}.mp4"
    run(
        "ffmpeg", "-v", "error", "-nostdin", "-y", "-filter_complex_threads", 4,
        *inputs, "-filter_complex_script", filters, "-map", "[out]",
        # After setpts FFmpeg can inherit the still image input's 25 fps.
        "-r", FPS, "-c:v", "libx264", "-threads", 6, "-crf", 17, "-preset", "veryfast",
        "-pix_fmt", "yuv420p", target, timeout=max(600, 15 * total / FPS),
    )
    return f"file {target.name}\nduration {total / FPS:.9f}\n"


def composition(root, work, scenes, duration, music, width, height, specs):
    cuts = frame_cuts(scenes, duration)
    specs = [
        scene_spec(specs, scene.get("uid", i + 1))
        for i, scene in enumerate(scenes)
    ]
    plan, parts = [], []
    batch = 12
    for start in range(0, len(scenes), batch):
        indices = range(start, min(start + batch, len(scenes)))
        parts.append(
            video_chunk(root, work, scenes, cuts, indices, width, height, specs, plan)
        )
    save(root / "montage.json", plan)
    playlist = work / "video.ffconcat"
    playlist.write_text("".join(parts), encoding="ascii")
    # Encode audio once for the full timeline, avoiding gaps at chunk boundaries.
    last = (cuts[-1] - cuts[-2]) / FPS
    spoken = scenes[-1].get("narration", "").strip()
    fade = min(0.10, last / 16) if spoken else min(duration / 3, 0.55)
    run(
        "ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "concat", "-i", playlist,
        "-stream_loop", -1, "-t", duration, "-i", music,
        "-map", "0:v", "-map", "1:a:0", "-c:v", "copy",
        "-af", f"atrim=duration={duration},asetpts=PTS-STARTPTS,aresample=48000,"
        f"afade=t=out:st={duration - fade}:d={fade}",
        "-c:a", "aac", "-ac", 2, "-b:a", "192k", "-ar", 48000,
        "-movflags", "+faststart", work / "reel.mp4", timeout=max(600, 2 * duration),
    )


def verify(video, duration, width=W, height=H):
    metadata = json.loads(
        run(
            "ffprobe",
            "-v",
            "error",
            "-of",
            "json",
            "-show_entries",
            "stream=codec_name,pix_fmt,width,height,nb_frames,duration,r_frame_rate,sample_rate,channels:format=duration,size",
            video,
        )
    )
    v, a = metadata["streams"]
    if (
        (
            v["codec_name"],
            v["width"],
            v["height"],
            v["pix_fmt"],
            v["r_frame_rate"],
            int(v["nb_frames"]),
        )
        != ("h264", width, height, "yuv420p", f"{FPS}/1", round(FPS * duration))
        or a["codec_name"] != "aac"
        or any(abs(float(s["duration"]) - duration) > 0.045 for s in (v, a))
    ):
        raise RuntimeError(f"MP4 wijkt af van het project: {metadata}")
    run(
        "ffmpeg", "-v", "error", "-xerror", "-i", video, "-f", "null", "-",
        timeout=max(600, 2 * duration),
    )
    return metadata


def render(log, project, board, scenes, *, post_root=None):
    root = log.root
    post_root = (post_root or root).resolve()
    duration = project["duration"]
    if scenes and all("frames" in row for row in scenes):
        duration = sum(row["frames"] for row in scenes) / FPS
        project = project | {"duration": duration}
    width, height = validate_dimensions(project.get("width", W), project.get("height", H))
    specs = (project.get("blueprint") or {}).get("scenes")
    with tempfile.TemporaryDirectory(dir=root, prefix="render-") as temp:
        work = Path(temp)
        with log.track("Muziek en geluidsritme"):
            # Keep the music between 60 and 160 BPM for both short cuts and long takes.
            phrases = max(1, round(duration / 8), min(len(scenes), round(duration / 3)))
            if project.get("music"):
                music = (post_root / project["music"]).resolve()
                if not music.is_relative_to(post_root) or not music.is_file():
                    raise ValueError("Het muziekbestand ontbreekt in de map van deze post.")
            elif board["mood"] == "silent":
                music = work / "silence.wav"
                run(
                    "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                    "-t", duration, "-c:a", "pcm_s16le", music,
                )
            else:
                music = work / "score.wav"
                score(music, duration, phrases, board["mood"])
            log.event(
                "music",
                mood=board["mood"],
                custom=bool(project.get("music")),
                bpm=480 * phrases / duration,
            )
        if any(s.get("narration", "").strip() for s in scenes):
            from instarocket.voice.synthesis import mix_voiceover

            music = mix_voiceover(
                log, project, scenes, music, work, cache=post_root / "voiceovers"
            )
        with log.track("Camerabewegingen, typografie en MP4"):
            composition(root, work, scenes, duration, music, width, height, specs)
        with log.track("Controle van beeld, geluid en cover"):
            video = work / "reel.mp4"
            save(log.debug / "ffprobe.json", verify(video, duration, width, height))
            first = scenes[0].get("frames", duration * FPS / len(scenes)) / FPS
            run(
                "ffmpeg",
                "-v",
                "error",
                "-ss",
                min(1.45, first / 2),
                "-i",
                video,
                "-frames:v",
                "1",
                "-q:v",
                "2",
                work / "cover.jpg",
            )
            for name in ("cover.jpg", "reel.mp4"):
                (work / name).replace(root / name)
