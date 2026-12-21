"""Frame-accurate editing, high-resolution camera moves and responsive typography."""

import json
from bisect import bisect_right

from instarocket.storage import load, save

from .layers import STYLE_KEYS, graphic, overlay, scene_spec
from .previews import publish, reset
from .video import FPS, H, W, encode, frame_cuts, run, validate_dimensions


def camera(scene, frames, width=W, height=H):
    # Crop around the selected focal point, then move in 4:4:4 at 3x output resolution.
    x, y = [max(0.0, min(1.0, scene.get(k, 50) / 100)) for k in ("focus_x", "focus_y")]
    i = scene["uid"] - 1
    u = f"on/{max(1, frames - 1)}"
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
        f"crop=w='max(1,min(iw,ih*{width}/{height}))':h='max(1,min(ih,iw*{height}/{width}))':"
        f"x='clip(iw*{x}-ow/2,0,iw-ow)':y='clip(ih*{y}-oh/2,0,ih-oh)':exact=1,"
        f"scale={3 * width}:{3 * height}:flags=bicubic,format=yuv444p,"
        f"zoompan=z='{z}':x='(iw-iw/zoom)*({fx})':y='(ih-ih/zoom)*({fy})':"
        f"d={frames}:s={width}x{height}:fps={FPS},setsar=1"
    )


def _transition(specs, cuts, index):
    """Keep the incoming transition within both shots, including a one-frame cut."""
    if not index:
        return "open", 0
    effect = specs[index]["transition"]
    available = min(cuts[index] - cuts[index - 1], cuts[index + 1] - cuts[index])
    if effect == "cut" or available < 2:
        return "cut", 0
    return effect, min(10, max(1, available // 4))


def _timeline(scenes, specs, cuts):
    """Make the edit available even when no local video needs encoding."""
    return [
        {
            "frame": cuts[i],
            "uid": scene.get("uid", i + 1),
            "frames": cuts[i + 1] - cuts[i],
            "motion": scene.get("motion", "auto"),
            "seconds": round(cuts[i] / FPS, 3),
            **{key: spec[key] for key in STYLE_KEYS if key in spec},
            "transition": _transition(specs, cuts, i)[0],
            "title": scene["title"],
            "line": scene["line"],
            "source": scene["source"],
            "visual": scene.get("visual", ""),
            "file": scene.get("file") or (scene.get("photo") or {}).get("file"),
        }
        for i, (scene, spec) in enumerate(zip(scenes, specs, strict=True))
    ]


def _has_visual(row):
    if row["source"] != "custom" or row["file"]:
        return True
    return row.get("screen_mode") != "off" and any(
        row.get(key, "").strip() for key in ("kicker", "title", "line")
    )


def video_chunk(log, work, scenes, cuts, indices, width, height, specs):
    """Keep FFmpeg's input count, filter memory and command line bounded."""
    # Reuse the preceding shot as pre-roll when a dissolve crosses a batch boundary.
    # The trim at the end removes it so the overlap never changes the timeline.
    root = log.root
    start_frame = cuts[indices.start]
    if _transition(specs, cuts, indices.start)[1]:
        indices = range(indices.start - 1, indices.stop)
    graph, inputs = [], []
    for j, i in enumerate(indices):
        scene = scenes[i]
        length = cuts[i + 1] - cuts[i]
        transition, incoming = _transition(specs, cuts, i)
        # A shot also used as pre-roll in the next batch needs identical motion here.
        overlap = _transition(specs, cuts, i + 1)[1] if i + 1 < len(scenes) else 0
        frames = length + overlap
        layer = work / f"{i:02}.png"
        filename = scene["file"]
        src = root / "assets" / filename if filename else None
        overlay(specs[i], scene, width, height, src is not None).save(layer)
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
        graph += [
            f"[{2 * j}:v]{camera(scene, frames, width, height)}[cam{i}]",
            f"[{2 * j + 1}:v]format=rgba[txt{i}]",
            (
                f"[cam{i}][txt{i}]overlay=shortest=1:"
                f"format=yuv444,format=yuv444p,settb=1/{FPS},setpts=N,fps={FPS}[v{i}]"
            ),
        ]
        if j:
            prev = f"v{i - 1}" if j == 1 else f"cut{i - 1}"
            if transition == "cut":
                # Concat cannot infer a single frame's duration from its neighbours.
                join = f"concat=n=2:v=1:a=0,settb=1/{FPS},setpts=N,fps={FPS}"
            else:
                offset = cuts[i] - cuts[indices.start]
                join = (
                    f"xfade=transition={transition}:duration={incoming / FPS:.7f}:"
                    f"offset={offset / FPS:.7f}"
                )
            graph.append(f"[{prev}][v{i}]{join}[cut{i}]")
    video = f"v{indices.start}" if len(indices) == 1 else f"cut{indices.stop - 1}"
    total = cuts[indices.stop] - start_frame
    skip = start_frame - cuts[indices.start]
    graph.append(
        f"[{video}]tpad=stop_mode=clone:stop_duration=0.2,"
        f"trim=start_frame={skip}:end_frame={skip + total},setpts=PTS-STARTPTS"
        ",format=yuv420p[out]"
    )
    filters = work / "montage.ffscript"
    filters.write_text(";\n".join(graph), encoding="ascii")
    target = work / f"part-{start_frame}.mp4"
    completed = bisect_right(cuts, start_frame) - 1

    def report(count):
        nonlocal completed
        # A scene is done only when all frames up to its ending cut are encoded.
        done = bisect_right(cuts, start_frame + min(count, total)) - 1
        if done > completed:
            completed = done
            log.event("progress", message=f"Scène {done} gerenderd", status=f"Renderen ({done}/{len(scenes)})")

    encode(
        "-y", "-filter_complex_threads", 4,
        *inputs, "-filter_complex_script", filters, "-map", "[out]",
        # After setpts FFmpeg can inherit the still image input's 25 fps.
        "-r", FPS, "-c:v", "libx264", "-threads", 6, "-crf", 17, "-preset", "veryfast",
        "-pix_fmt", "yuv420p", target, on_frame=report, timeout=max(600, 15 * total / FPS),
    )
    # A mixed edit can contain blank timing guides. Leave those ranges open for live media.
    for i in indices:
        if cuts[i] >= start_frame and _has_visual(scenes[i]):
            publish(root, target.resolve(), start=cuts[i] / FPS, duration=(cuts[i + 1] - cuts[i]) / FPS,
                    offset=(cuts[i] - start_frame) / FPS)
    return f"file {target.name}\nduration {total / FPS:.9f}\n"


def composition(log, work, scenes, cuts, audio, width, height, specs, target):
    duration = cuts[-1] / FPS
    parts = []
    # Show the opening promptly, then amortize encoder startup on longer edits.
    start, batch = 0, 1
    while start < len(scenes):
        indices = range(start, min(start + batch, len(scenes)))
        parts.append(video_chunk(log, work, scenes, cuts, indices, width, height, specs))
        start, batch = indices.stop, min(12, batch * 2)
    log.event("progress", message="Beeld en geluid samenvoegen", status="Samenvoegen")
    playlist = work / "video.ffconcat"
    playlist.write_text("".join(parts), encoding="ascii")
    # Encode audio once for the full timeline, avoiding gaps at chunk boundaries.
    last = (cuts[-1] - cuts[-2]) / FPS
    spoken = scenes[-1].get("narration", "").strip()
    fade = min(0.10, last / 16) if spoken else min(duration / 3, 0.55)
    audio_input = (
        ("-stream_loop", -1, "-t", duration, "-i", audio)
        if audio is not None
        else ("-f", "lavfi", "-t", duration, "-i", "anullsrc=r=48000:cl=stereo")
    )
    run(
        "ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "concat", "-i", playlist,
        *audio_input,
        "-map", "0:v", "-map", "1:a:0", "-c:v", "copy",
        "-af", f"atrim=duration={duration},asetpts=PTS-STARTPTS,aresample=48000,"
        f"afade=t=out:st={duration - fade}:d={fade}",
        "-c:a", "aac", "-ac", 2, "-b:a", "192k", "-ar", 48000,
        "-movflags", "+faststart", target, timeout=max(600, 2 * duration),
    )


def verify(video, duration, width=W, height=H):
    metadata = json.loads(
        run(
            "ffprobe",
            "-v",
            "error",
            "-of",
            "json",
            "-protocol_whitelist",
            "file",
            "-f",
            "mov",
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
        "ffmpeg", "-v", "error", "-xerror", "-protocol_whitelist", "file",
        "-f", "mov", "-i", video, "-f", "null", "-",
        timeout=max(600, 2 * duration),
    )
    return metadata


def render(log, project, scenes, *, post_root=None):
    root = log.root
    post_root = (post_root or root).resolve()
    duration = project["duration"]
    if scenes and all("frames" in row for row in scenes):
        duration = sum(row["frames"] for row in scenes) / FPS
        project = project | {"duration": duration}
    width, height = validate_dimensions(project.get("width", W), project.get("height", H))
    template = (project.get("blueprint") or {}).get("scenes")
    specs = [scene_spec(template, scene.get("uid", i + 1), scene) for i, scene in enumerate(scenes)]
    scenes = [
        row | {"narration": ""} if style.get("voice_mode") == "off" else row
        for row, style in zip(scenes, specs, strict=True)
    ]
    work = root / "render"
    work.mkdir(exist_ok=True)
    checked = log.debug / "ffprobe.json"
    checked.unlink(missing_ok=True)
    custom = project.get("finishing") or project.get("music_direction") or any(
        s["source"] == "custom" or s.get("references") for s in scenes
    )
    video = root / "reel.mp4"
    cuts = frame_cuts(scenes, duration)
    plan = _timeline(scenes, specs, cuts)
    target = video
    if custom:
        target = root / "input.mp4" if any(map(_has_visual, plan)) else None
    music = None
    if project.get("background_music") and not project.get("music_direction"):
        if not project.get("music"):
            raise ValueError("Kies een muziekbestand of schakel achtergrondmuziek uit.")
        music = (post_root / project["music"]).resolve()
        if not music.is_relative_to(post_root) or not music.is_file():
            raise ValueError("Het muziekbestand ontbreekt in de map van deze post.")
    spoken = project.get("voice") and any(s.get("narration", "").strip() for s in scenes)
    audio = work / "voice-mix.wav" if spoken else music
    reuse = False
    if custom:
        from .finish import base_signature, finish

        saved = work / "base.json"
        reuse = saved.is_file() and load(saved) == base_signature(root, post_root, project, scenes, target, audio)
    if reuse:
        log.event("progress", message="Tijdlijn hergebruikt", status="Hervatten")
    else:
        reset(root)
        save(root / "montage.json", plan)
        log.event("music", file=music.name if music else None)
        if spoken:
            from instarocket.voice.synthesis import mix_voiceover

            audio = mix_voiceover(
                log, project, scenes, music, work, cache=post_root / "voiceovers"
            )
            publish(root, audio.resolve(), duration=duration)
        if target:
            with log.track("Camerabewegingen, typografie en MP4", status=f"Renderen (0/{len(scenes)})"):
                local = [row | entry for row, entry in zip(scenes, plan, strict=True)]
                composition(log, work, local, cuts, audio, width, height, specs, target)
    metadata = None
    if custom:
        with log.track("AI bouwt de video", ai=True, status="AI-productie"):
            metadata = finish(log, project, scenes, target, audio, post_root=post_root)
    with log.track("Controle van beeld, geluid en cover", status="Eindcontrole"):
        metadata = metadata or verify(video, duration, width, height)
        first = scenes[0].get("frames", duration * FPS / len(scenes)) / FPS
        run(
            "ffmpeg", "-y",
            "-v",
            "error",
            "-ss",
            min(1.45, first / 2, max(0, first - 1 / FPS)),
            "-i",
            video,
            "-frames:v",
            "1",
            "-q:v",
            "2",
            root / "cover.jpg",
        )
        save(checked, metadata)
