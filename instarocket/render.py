"""Frame-accurate editing, high-resolution camera moves and responsive typography."""

import json
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .log import save
from .sound import score

FPS = 30
W, H = 1080, 1920
CREAM = "#fff8e9"


def validate_dimensions(width, height):
    """Validate a square-pixel canvas suitable for H.264 with 4:2:0 chroma."""
    if not all(type(v) is int and 360 <= v <= 2160 and v % 2 == 0 for v in (width, height)):
        raise ValueError("Kies voor breedte en hoogte even aantallen pixels van 360 t/m 2160.")
    if width > 2 * height or height > 2 * width:
        raise ValueError("De beeldverhouding moet tussen 1:2 en 2:1 liggen.")
    if width * height > 4_200_000:
        raise ValueError("Kies een resolutie van maximaal 4,2 megapixels.")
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


def font(size, serif=False):
    for name in (
        ["GeorgiaPro-Regular.ttf", "georgia.ttf", "DejaVuSerif.ttf"]
        if serif
        else ["segoeuisb.ttf", "arialbd.ttf", "DejaVuSans.ttf"]
    ):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


def fit(draw, text, size, width, serif=False, *, scale=1):
    size = round(size * scale)
    while size > 1:
        f = font(size, serif)
        if draw.textlength(text, font=f) <= width:
            return f
        size -= max(1, round(2 * scale))
    raise ValueError(f"Titel te lang voor het beeld: {text}")


def titles(path, scene, count, duration, width=W, height=H):
    cover = scene["id"] == 1
    layer = Image.new("RGBA", (width, height))
    d = ImageDraw.Draw(layer)
    # Keep the title baseline in the lower third. Scale the label, fonts and
    # line spacing together so the block stays compact on wide canvases.
    scale = min(width / W, height / 1350)

    def baseline(y):
        return round(1320 * height / H + (y - 1320) * scale)

    # A smooth veil keeps the letters readable on snow, daylight and night shots.
    start = round(690 * height / H)
    for y in range(start, height):
        u = min(1, (y - start) / (710 * height / H))
        opacity = round((178 if cover else 193) * u * u * (3 - 2 * u))
        d.line((0, y, width, y), fill=(5, 12, 22, opacity))
    center = width // 2 if cover else round(82 * width / W)

    def text(content, y, size, serif=False, colour=CREAM):
        limit = (890 if cover else 825) * width / W
        f = fit(d, content, size, limit, serif, scale=scale)
        anchor = "ms" if cover else "ls"
        y = baseline(y)
        d.text((center, y + round(4 * scale)), content, font=f, fill=(8, 8, 18, 85), anchor=anchor)
        d.text((center, y), content, font=f, fill=colour, anchor=anchor)

    if cover:
        text(scene["title"], 1324, 240, True)
        text(scene["line"], 1450, 49)
        tag = "  ".join(str(duration)) + "    S E C O N D E N"
        f = font(round(27 * scale))
        x = round((width - d.textlength(tag, font=f) - 48 * scale) / 2)
        d.ellipse((x, baseline(1050), x + round(28 * scale), baseline(1078)), fill="#ff593d")
        d.text((x + round(49 * scale), baseline(1065)), tag, anchor="lm", font=f, fill=CREAM)
    else:
        x = center + round(scale)
        d.ellipse((x, baseline(1140), x + round(30 * scale), baseline(1170)), fill="#ff593d")
        d.text(
            (center + round(53 * scale), baseline(1155)),
            f"{scene['id']:02}    /    {count:02}",
            anchor="lm",
            font=font(round(32 * scale)),
            fill=CREAM,
        )
        text(scene["title"], 1320, 133, True)
        text(scene["line"], 1425, 49)
    layer.save(path)


def camera(scene, frames, width=W, height=H):
    # Crop around the selected focal point, then move in 4:4:4 at 3x output resolution.
    x, y = [max(0.0, min(1.0, scene[k] / 100)) for k in ("focus_x", "focus_y")]
    i = scene["id"] - 1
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
        f"d={frames}:s={width}x{height}:fps={FPS},setsar=1,eq=saturation=1.07:contrast=1.028"
    )


def frame_cuts(scenes, duration):
    """Return shared video and narration boundaries in output frames."""
    count = len(scenes)
    if not count:
        raise ValueError("Er ontbreken scènes op de tijdlijn.")
    if all("frames" in scene for scene in scenes):
        cuts = [0]
        for scene in scenes:
            cuts.append(cuts[-1] + scene["frames"])
        if cuts[-1] != duration * FPS or any(scene["frames"] < 2 * FPS for scene in scenes):
            raise ValueError("Ongeldige tijdlijn. Elke scène moet minstens twee seconden duren.")
        return cuts
    return [round(i * duration * FPS / count) for i in range(count + 1)]


def composition(root, work, scenes, duration, music, width=W, height=H, *, artwork=None):
    validate_dimensions(width, height)
    count = len(scenes)
    cuts = frame_cuts(scenes, duration)
    graph, inputs, plan = [], [], []
    overlap = 10
    rise = round(52 * height / H)
    for i, scene in enumerate(scenes):
        frames = cuts[i + 1] - cuts[i] + (overlap if i < count - 1 else 0)
        layer = work / f"{i:02}.png"
        if artwork:
            artwork.layer(i).save(layer)
            src = artwork.background(i, work)
            shot = artwork.camera(i)
        else:
            titles(layer, scene, count, duration, width, height)
            src = root / "assets" / scene["photo"]["file"]
            shot = scene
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
        start = 0 if i == 0 else 0.19
        end = (cuts[i + 1] - cuts[i]) / FPS - 0.30
        fade = f",fade=t=in:st={start}:d=0.36:alpha=1,fade=t=out:st={end}:d=0.33:alpha=1"
        movement = f"{rise}*pow(clip(1-(t-{start})/0.55,0,1),3)"
        if artwork:
            # The first frame doubles as the poster. Keep the masthead and photo
            # mat visible between shots, then transition the entire composition.
            fade = ""
            movement = "0" if i == 0 else f"{rise}*pow(clip(1-t/0.48,0,1),3)"
        countdown = artwork and artwork.countdown(i)
        target = "dialbase" if countdown else f"v{i}"
        graph += [
            f"[{2 * i}:v]{camera(shot, frames, width, height)}[cam{i}]",
            f"[{2 * i + 1}:v]format=rgba{fade}[txt{i}]",
            (
                f"[cam{i}][txt{i}]overlay=shortest=1:x=0:y='{movement}':"
                f"format=yuv444,format=yuv444p,settb=1/{FPS},setpts=N,fps={FPS}[{target}]"
            ),
        ]
        if countdown:
            graph.extend(artwork.counter_filters(2 * count + 1, (cuts[i + 1] - cuts[i]) / FPS, FPS))
        transition = ["fade", "fade", "smoothup", "fade", "hblur", "smoothleft", "fade", "fade"][
            i % 8
        ]
        if artwork:
            transition = "fade"
        if i:
            prev = "v0" if i == 1 else f"cut{i - 1}"
            graph.append(
                f"[{prev}][v{i}]xfade=transition={transition}:duration={overlap / FPS:.7f}:"
                f"offset={cuts[i] / FPS:.7f}[cut{i}]"
            )
        plan.append(
            {
                "frame": cuts[i],
                "frames": cuts[i + 1] - cuts[i],
                "motion": scene.get("motion", "auto"),
                "seconds": round(cuts[i] / FPS, 3),
                "transition": transition if i else "open",
                "title": scene["title"],
                "line": scene["line"],
                "source": scene["source"],
                "file": scene["photo"]["file"],
                **({"text_position": scene["text_position"]} if scene.get("text_position") else {}),
            }
        )
    graph.append(
        f"[cut{count - 1}]tpad=stop_mode=clone:stop_duration=0.2,trim=end_frame={duration * FPS},"
        f"fade=t=out:st={duration - 0.37}:d=0.37,format=yuv420p[out]"
    )
    inputs += ["-stream_loop", "-1", "-i", music]
    if artwork and artwork.countdown(1):
        inputs.extend(artwork.counter_input(work, (cuts[2] - cuts[1]) / FPS))
    # Keep the last spoken word audible. Each narration ends at least 0.1 s
    # before the cut and the voice mixer fades its music bed separately.
    fade = 0.10 if scenes[-1].get("narration", "").strip() else 0.55
    graph.append(
        f"[{count * 2}:a]atrim=duration={duration},asetpts=PTS-STARTPTS,"
        f"aresample=48000,afade=t=out:st={duration - fade}:d={fade}[aud]"
    )
    filters = work / "montage.ffscript"
    filters.write_text(";\n".join(graph), encoding="ascii")
    save(root / "montage.json", plan)
    return [
        "ffmpeg",
        "-v",
        "error",
        "-nostdin",
        "-y",
        "-filter_complex_threads",
        "4",
        *inputs,
        "-filter_complex_script",
        filters,
        "-map",
        "[out]",
        "-map",
        "[aud]",
        "-t",
        duration,
        "-c:v",
        "libx264",
        "-threads",
        "6",
        "-crf",
        "17",
        "-preset",
        "veryfast",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-ac",
        "2",
        "-b:a",
        "192k",
        "-ar",
        "48000",
        "-movflags",
        "+faststart",
        work / "reel.mp4",
    ]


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
        != ("h264", width, height, "yuv420p", "30/1", FPS * duration)
        or a["codec_name"] != "aac"
        or any(abs(float(s["duration"]) - duration) > 0.045 for s in (v, a))
    ):
        raise RuntimeError(f"MP4 wijkt af van het project: {metadata}")
    run("ffmpeg", "-v", "error", "-xerror", "-i", video, "-f", "null", "-")
    return metadata


def render(log, project, board, scenes):
    from .fauna_render import LENGTHS, PHOTO, Artwork, bird_mix, silence

    root, duration = log.root, project["duration"]
    width, height = validate_dimensions(project.get("width", W), project.get("height", H))
    template = (project.get("blueprint") or {}).get("format")
    artwork = None
    if template in LENGTHS:
        artwork = Artwork(root, project, board, scenes, width, height)
        if artwork.call and scenes[1].get("narration", "").strip():
            # A local rewrite can supply a spoken clue. A field recording has
            # priority during the listening slot, even in an older saved draft.
            scenes = list(scenes)
            scenes[1] = {**scenes[1], "narration": ""}
            log.event("reserved_for_bird_call", scene=2)
    with tempfile.TemporaryDirectory(dir=root, prefix="render-") as temp:
        work = Path(temp)
        with log.track("Muziek en geluidsritme"):
            if project["music"]:
                music = Path(project["music"])
            elif template == PHOTO and not project.get("voice"):
                music = work / "silence.wav"
                silence(music, duration)
            else:
                music = work / "score.wav"
                score(music, duration, len(scenes), board["mood"])
            log.event(
                "music",
                mood=board["mood"],
                custom=bool(project["music"]),
                bpm=480 * len(scenes) / duration,
            )
        if any(s.get("narration", "").strip() for s in scenes):
            from .voice import mix_voiceover

            music = mix_voiceover(log, project, scenes, music, work)
        if artwork and artwork.call:
            with log.track("Vogelgeluid in de luisterronde"):
                cuts = frame_cuts(scenes, duration)
                music = bird_mix(
                    root / "bird-call.wav", music, work, duration, cuts[1] / FPS, cuts[2] / FPS
                )
                log.event(
                    "bird_call",
                    file="bird-call.wav",
                    scene=2,
                    start=cuts[1] / FPS,
                    end=cuts[2] / FPS,
                )
        with log.track("Camerabewegingen, typografie en MP4"):
            command = composition(
                root, work, scenes, duration, music, width, height, artwork=artwork
            )
            run(*command)
        with log.track("Controle van beeld, geluid en cover"):
            video = work / "reel.mp4"
            save(log.debug / "ffprobe.json", verify(video, duration, width, height))
            run(
                "ffmpeg",
                "-v",
                "error",
                "-ss",
                "1.45",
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
