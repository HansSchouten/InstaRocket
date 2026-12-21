"""FaunaMap film graphics. No bird pixels are used by either opening quiz shot."""

import math
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from .log import load
from .sound import RATE

BRAND = Path(__file__).with_name("branding")
COUNTRY, QUIZ, PHOTO = "country-spotlight", "guess-bird-reel", "photo-of-the-week"
LENGTHS = {COUNTRY: 5, QUIZ: 4, PHOTO: 3}
INK, PAPER, IVORY = "#0e302d", "#f7f3e8", "#fffdf2"
GOLD, LIME, MINT = "#ffd181", "#dcff88", "#bcf1d8"
RESAMPLE = Image.Resampling.LANCZOS
DIAL_FPS = 15


def silence(path, duration):
    """Keep the same AAC stream layout for a deliberately silent community photo."""
    with wave.open(str(path), "wb") as target:
        target.setparams((2, 2, RATE, round(duration * RATE), "NONE", ""))
        target.writeframes(bytes(round(duration * RATE) * 4))


def bird_mix(source, music, work, duration, start, end):
    """Play a natural-speed call between voice slots and duck the music underneath."""
    from .render import run

    def decode(path, seconds, channels, *, repeat=False):
        opts = ["-stream_loop", "-1"] if repeat else []
        raw = run(
            "ffmpeg",
            "-v",
            "error",
            "-nostdin",
            *opts,
            "-i",
            path,
            "-vn",
            "-t",
            seconds,
            "-ar",
            RATE,
            "-ac",
            channels,
            "-f",
            "f32le",
            "-",
        )
        return np.frombuffer(raw, dtype="<f4")

    bed = decode(music, duration, 2, repeat=True).reshape(-1, 2).copy()
    left, right = round(start * RATE), round(end * RATE)
    if not 0 <= left < right <= len(bed):
        raise ValueError("Het geluidsfragment valt buiten de tijdlijn.")
    call = decode(source, end - start, 1).copy()
    level = np.max(np.abs(call), initial=0)
    if level < 1e-6:
        raise ValueError("Het gekozen vogelgeluid is stil. Gebruik een andere opname.")
    rms = np.sqrt(np.mean(call**2, dtype=np.float64))
    call *= min(0.16 / rms, 0.79 / level)
    # Keep fades inside the listening interval so adjacent narration stays intact.
    region = bed[left:right]
    ramp = round(0.18 * RATE)
    envelope = np.clip(
        np.minimum(np.arange(len(region)), np.arange(len(region))[::-1]) / ramp, 0, 1
    )
    region *= (1 - 0.94 * envelope[:, None]).astype("float32")
    stop = len(region) - ramp
    for pos in range(ramp, stop, len(call) + round(0.36 * RATE)):
        part = call[: stop - pos].copy()
        if len(part) < round(0.20 * RATE):
            break
        edge = min(len(part) // 3, round(0.08 * RATE))
        fade = np.sin(np.linspace(0, np.pi / 2, edge)) ** 2
        part[:edge] *= fade
        part[-edge:] *= fade[::-1]
        region[pos : pos + len(part)] += part[:, None]
    target = work / "bird-mix.wav"
    with wave.open(str(target), "wb") as out:
        out.setparams((2, 2, RATE, len(bed), "NONE", ""))
        out.writeframes(np.rint(np.clip(bed, -1, 1) * 32767).astype("<i2").tobytes())
    return target


@lru_cache(maxsize=192)
def face(size, kind="body"):
    fonts = {
        "title": ("GeorgiaPro-SemiBold.ttf", "georgia.ttf", "DejaVuSerif.ttf"),
        "italic": ("GeorgiaPro-Italic.ttf", "georgiai.ttf", "DejaVuSerif-Italic.ttf"),
        "body": ("seguisb.ttf", "arial.ttf", "DejaVuSans.ttf"),
        "label": ("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"),
    }
    for family in fonts[kind]:
        try:
            return ImageFont.truetype(family, size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


def fit_lines(text, width, size, kind, lines=1):
    """Wrap words at full size first. Use a smaller face only when necessary."""
    words = str(text or "").split()
    if not words:
        return [], face(size, kind)
    for pt in range(size, 6, -2):
        font = face(pt, kind)
        result = []
        for word in words:
            if font.getlength(word) > width:
                break
            if result and font.getlength(result[-1] + " " + word) <= width:
                result[-1] += " " + word
            else:
                result.append(word)
            if len(result) > lines:
                break
        else:
            return result, font
    return [" ".join(words)], face(7, kind)


def open_rgb(path):
    with Image.open(path) as raw:
        raw.draft("RGB", (1920, 1920))
        return ImageOps.exif_transpose(raw).convert("RGB")


def crop(photo, shape, scene, zoom=1):
    w, h = photo.size
    ratio = shape[0] / shape[1]
    dw, dh = min(w, h * ratio) / zoom, min(h, w / ratio) / zoom
    left = max(0, min(w - dw, scene.get("focus_x", 50) * w / 100 - dw / 2))
    top = max(0, min(h - dh, scene.get("focus_y", 50) * h / 100 - dh / 2))
    return photo.resize(shape, RESAMPLE, box=(left, top, min(w, left + dw), min(h, top + dh)))


@lru_cache(maxsize=12)
def brand(width, dark=False):
    with Image.open(BRAND / ("faunamap-dark.png" if dark else "faunamap.png")) as raw:
        return raw.convert("RGBA").resize((width, round(raw.height * width / raw.width)), RESAMPLE)


def forest(size):
    """Procedural backlight, shallow-focus foliage and layers of defocused sunlight."""
    w, h = size
    rng = np.random.default_rng(2026)
    y, x = np.mgrid[0:1:480j, 0:1:320j]
    sun = np.exp(-2.2 * ((x - 0.94) ** 2 + (y * 1.7 + 0.02) ** 2))
    glow = np.exp(-7 * ((x - 0.09) ** 2 + (y * 1.5 - 0.81) ** 2))
    light = (
        np.array([4, 31, 34])
        + sun[..., None] * np.array([93, 108, 52])
        + glow[..., None] * np.array([7, 63, 43])
    )
    canvas = Image.fromarray(light.astype("uint8"))
    for blur in (15, 7, 3):
        dust = Image.new("RGBA", canvas.size)
        pen = ImageDraw.Draw(dust)
        for _ in range(45):
            cx, cy = rng.uniform((-30, -20), (350, 480))
            radius = rng.uniform(blur * 0.6, blur * 4.3)
            color = (211, 238, 140) if cy < 150 or cx < 100 else (43, 151, 117)
            opacity = round(rng.uniform(6, 40) * (1.12 - cy / 510))
            pen.ellipse(
                (cx - radius, cy - radius, cx + radius, cy + radius), fill=(*color, opacity)
            )
        dust = dust.filter(ImageFilter.GaussianBlur(blur))
        canvas.paste(dust, mask=dust)
    return canvas.resize((w, h), RESAMPLE)


def dial(size, remaining, value):
    """The countdown is an isolated, transparent 15 fps sprite, never a photo mask."""
    d = 660
    im = Image.new("RGBA", (d, d))
    pen = ImageDraw.Draw(im)
    pen.ellipse((26, 26, 634, 634), fill=(6, 33, 30, 125), outline=(232, 255, 194, 88), width=2)
    for i in range(72):
        a = i * math.tau / 72
        dx, dy = math.sin(a), -math.cos(a)
        r = 270 if i % 6 == 0 else 282
        color = (235, 252, 205, 202) if i % 6 == 0 else (232, 255, 198, 100)
        pen.line((330 + dx * r, 330 + dy * r, 330 + dx * 290, 330 + dy * 290), fill=color, width=3)
    if value == "?":
        pen.arc((24, 24, 636, 636), 215, 313, fill=LIME, width=8)
        pen.arc((24, 24, 636, 636), 35, 133, fill=LIME, width=8)
    else:
        pen.arc((22, 22, 638, 638), -90, 270 - 360 * (1 - remaining), fill=LIME, width=11)
        angle = math.tau * remaining
        px, py = 330 + 302 * math.sin(angle), 330 - 302 * math.cos(angle)
        pen.ellipse((px - 15, py - 15, px + 15, py + 15), fill=LIME)
    font = face(370 if value == "?" else 285, "italic" if value == "?" else "title")
    l, t, r, b = pen.textbbox((0, 0), value, font=font)
    pen.text((330 - (l + r) / 2, 327 - (t + b) / 2), value, font=font, fill=IVORY)
    return im if d == size else im.resize((size, size), RESAMPLE)


class Artwork:
    """Layout in a shared design space. The film and the still proof use the same artwork."""

    def __init__(self, root, project, board, scenes, width, height):
        self.root, self.scenes = Path(root), scenes
        self.format = project["blueprint"]["format"]
        if len(scenes) != LENGTHS[self.format]:
            raise ValueError(
                f"{self.format} heeft {LENGTHS[self.format]} scènes nodig. Herstel de ontbrekende scène."
            )
        self.info = project.get("fauna") or {}
        self.shots = board.get("scenes", [])
        self.output = width, height
        self.scale = min(width / 1080, height / 1680)
        self.w, self.h = self.size = round(width / self.scale), round(height / self.scale)
        self.x = round(self.w * 0.078)
        self.area = self.w - 2 * self.x
        self.call = (self.root / "bird-call.wav").is_file() and self.format == QUIZ

    def path(self, index):
        return self.root / "assets" / self.scenes[index]["photo"]["file"]

    def hidden(self, index):
        return self.format == QUIZ and index < 2

    def position(self, i):
        s = self.scenes[i]
        return s.get("text_position") or ("top" if s.get("focus_y", 50) > 64 else "bottom")

    def fit_text(
        self, text, y, size, kind="body", color=IVORY, *, lines=1, center=False, width=None
    ):
        rows, font = fit_lines(text, width or self.area, size, kind, lines)
        for row in rows:
            self.pen.text(
                (self.w // 2 if center else self.x, y),
                row,
                anchor="mt" if center else "lt",
                font=font,
                fill=color,
            )
            y += round(font.size * 1.12)
        return y

    def label(self, text, y, color, *, x=None, size=30, spacing=5, align="left"):
        text = " ".join(str(text).upper().split())
        start = self.x if x is None else x
        width = self.area if align != "left" else self.w - self.x - start
        for pt in range(size, 7, -1):
            font = face(pt, "label")
            total = sum(font.getlength(c) + spacing for c in text) - spacing
            if total <= width:
                break
        if align == "center":
            start = (self.w - total) / 2
        if align == "right":
            start = self.w - self.x - total
        for c in text:
            self.pen.text((start, y), c, anchor="lm", font=font, fill=color)
            start += font.getlength(c) + spacing

    def masthead(self, dark=False):
        y = round(0.105 * self.h)
        im = brand(291, dark)
        self.canvas.alpha_composite(im, (self.x, y - im.height // 2))
        return y

    def shade(self, top=False):
        """Feathered green-black shade leaves the focal area untouched."""
        start, end = (0.32, 0.65) if not top else (0.34, 0.69)
        y = np.linspace(0, 1, self.h)[:, None]
        u = np.clip(((1 - y if top else y) - start) / (end - start + 0.13), 0, 1)
        alpha = np.maximum(228 * u * u * (3 - 2 * u), 160 * np.clip(1 - y / 0.24, 0, 1))
        self.canvas.paste(
            (3, 23, 23, 255),
            (0, 0, self.w, self.h),
            Image.fromarray(alpha.astype("uint8")).resize(self.size),
        )

    def paper_box(self):
        top = self.position(0) == "top"
        return (
            self.x,
            round(self.h * (0.322 if top else 0.206)),
            self.w - self.x,
            round(self.h * (0.816 if top else 0.702)),
        )

    def paper(self, scene):
        l, t, r, b = self.paper_box()
        self.pen.rectangle((0, 0, self.w, self.h), fill=PAPER)
        self.pen.rectangle((l, t, r, b), fill=(0, 0, 0, 0))
        y = self.masthead(True)
        week = str(self.info.get("week") or "").strip().lstrip("#")
        self.label("WEEK " + week.zfill(2) if week else "WEEKLY", y, INK, align="right")
        self.pen.line((self.x, y + 56, self.w - self.x, y + 56), fill=INK, width=2)
        self.label("Photo of the week", y + 105, "#365549", size=36, spacing=7)
        title = scene["title"]
        if "photo of the week" in title.casefold() and self.info.get("species"):
            title = self.info["species"]
        y = y + 149 if self.position(0) == "top" else b + 44
        y = self.fit_text(title, y, 92, "title", INK)
        subtitle = scene["line"] or self.info.get("scientific")
        self.fit_text(subtitle, y + 5, 44, "italic", "#46655b")

    def pin(self, y, color):
        x = self.x + 17
        self.pen.ellipse((x - 16, y - 20, x + 16, y + 12), outline=color, width=4)
        self.pen.ellipse((x - 4, y - 8, x + 4, y), fill=color)
        self.pen.line((x - 11, y + 8, x, y + 22, x + 11, y + 8), fill=color, width=4, joint="curve")

    def trail(self, y):
        """Preview the three field stops as circular crops from the chosen photos."""
        radius = 60
        mask = Image.new("L", (2 * radius, 2 * radius))
        ImageDraw.Draw(mask).ellipse((0, 0, 2 * radius - 1, 2 * radius - 1), fill=255)
        for i in range(3):
            x = self.x + radius + i * 228
            if i:
                # A line of dots keeps the path legible against uneven landscapes.
                for d in range(1, 6):
                    left = x - radius - 18 * d
                    top = y + round(10 * math.sin(math.pi * d / 6)) * (-1) ** i
                    self.pen.ellipse((left - 3, top - 3, left + 3, top + 3), fill=GOLD)
            self.pen.ellipse(
                (x - radius - 5, y - radius - 5, x + radius + 4, y + radius + 4), fill=PAPER
            )
            shot = self.scenes[i + 1]
            cover = crop(open_rgb(self.path(i + 1)), mask.size, shot, zoom=1.35)
            self.canvas.paste(cover, (x - radius, y - radius), mask)

    def feature(self, index, scene):
        top = self.position(index) == "top"
        self.shade(top)
        head = self.masthead()
        country = self.format == COUNTRY
        accent = GOLD if country else LIME if self.format == QUIZ else MINT
        shot = self.shots[index] if index < len(self.shots) else {}
        scientific = shot.get("scientific") if country else self.info.get("scientific")
        y = round(self.h * (0.21 if top else 0.582))
        if country and index == 0:
            if not top:
                y -= 65
            self.pin(y, accent)
            self.label("Country spotlight", y, accent, x=self.x + 55)
            y = self.fit_text(scene["title"], y + 48, 166, "title")
            y = self.fit_text(scene["line"], y + 4, 50, lines=2)
            self.trail(y + 90)
            return
        if country:
            self.label(f"{index:02}  /  03", head, IVORY, align="right", spacing=3)
            self.pin(y, accent)
            self.label(
                shot.get("place") or self.info.get("country") or "Birding guide",
                y,
                accent,
                x=self.x + 55,
                spacing=3,
            )
        else:
            self.label("The answer" if self.format == QUIZ else "In focus", y, accent)
            self.pen.line((self.x, y - 46, self.x + 90, y - 46), fill=accent, width=6)
        y = self.fit_text(scene["title"], y + 47, 108, "title")
        if scientific and str(scientific).casefold() not in {
            scene["title"].casefold(),
            scene["line"].casefold(),
        }:
            y = self.fit_text(scientific, y + 4, 46, "italic", accent)
        self.fit_text(scene["line"], y + 26, 45, lines=2)

    def listening(self, index, scene):
        y = self.masthead()
        if self.call:
            self.label("Sound on", y, IVORY, align="right", size=27)
        cx, cy = self.w / 2, 0.397 * self.h
        for side in (-1, 1):
            for i in range(0, round(cx - 350), 16):
                x = cx + side * (350 + i)
                amplitude = (14 + 80 * math.sin(0.019 * i) ** 2 + 26 * math.sin(0.26 * i) ** 2) * (
                    0.55 + 0.45 * math.cos(0.034 * i)
                )
                self.pen.rounded_rectangle(
                    (x - 4, cy - amplitude, x + 4, cy + amplitude), radius=4, fill=LIME
                )
        if index == 0:
            self.canvas.alpha_composite(dial(660, 1, "?"), (round(cx - 330), round(cy - 330)))
        self.label(
            "Bird quiz" if not index else "Your clue",
            self.h * 0.629,
            LIME,
            align="center",
            spacing=7,
        )
        y = self.fit_text(scene["title"], round(0.664 * self.h), 114, "title", center=True)
        self.fit_text(scene["line"], y + 20, 48, lines=2, center=True, width=self.area * 0.92)

    def phone(self):
        path = self.root / "app-screen.jpg"
        height = round(0.405 * self.h)
        width = round(0.466 * height)
        if path.is_file():
            screen = open_rgb(path)
        elif self.format == COUNTRY and self.info.get("country", "").casefold() in {
            "nl",
            "nederland",
            "netherlands",
            "the netherlands",
        }:
            screen = open_rgb(BRAND / "map.jpg")
        else:
            # A viewfinder with the actual subject avoids an unrelated species
            # or a different country's map when there is no matching screenshot.
            i = 2 if self.format == QUIZ else 0
            screen = crop(open_rgb(self.path(i)), (width, height), self.scenes[i])
            lens = ImageDraw.Draw(screen, "RGBA")
            for dx, dy in [(1, 1), (1, -1), (-1, 1), (-1, -1)]:
                x, y = (
                    width // 2 - dx * round(0.36 * width),
                    height // 2 - dy * round(0.21 * height),
                )
                lens.line(
                    (x + dx * 45, y, x, y, x, y + dy * 45), fill=(255, 255, 255, 200), width=5
                )
            lens.rectangle((0, height - 152, width, height), fill=(5, 25, 24, 176))
            lens.ellipse(
                (width // 2 - 48, height - 126, width // 2 + 48, height - 30),
                outline=IVORY,
                width=5,
            )
            lens.ellipse((width // 2 - 38, height - 116, width // 2 + 38, height - 40), fill=IVORY)
        im = Image.new("RGBA", (width + 52, height + 52))
        frame = ImageDraw.Draw(im)
        for offset, fill in ((2, "#c0d0ca"), (5, "#576565"), (8, "#1b2627"), (13, "#080f10")):
            frame.rounded_rectangle(
                (offset, offset, im.width - offset - 1, im.height - offset - 1),
                radius=75 - offset,
                fill=fill,
            )
        mask = Image.new("L", (width, height))
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, width - 1, height - 1), radius=48, fill=255)
        im.paste(ImageOps.fit(screen, (width, height), RESAMPLE), (26, 26), mask)
        return im

    def invitation(self, scene):
        self.pen.rectangle((0, 0, self.w, self.h), fill=(5, 32, 31, 190))
        logo = brand(479)
        self.canvas.alpha_composite(logo, ((self.w - logo.width) // 2, round(self.h * 0.105)))
        y = round(0.203 * self.h)
        if self.format == PHOTO:
            side = round(0.334 * self.h)
            edge = (self.w - side) // 2
            box = (edge, y, edge + side, y + side)
            self.pen.rectangle((edge - 10, y - 10, edge + side + 10, y + side + 10), fill=PAPER)
            shot = crop(open_rgb(self.path(len(self.scenes) - 1)), (side, side), scene)
            self.canvas.paste(shot, box)
            author = self.info.get("photographer") or scene["photo"].get("author")
            if author:
                self.fit_text(f"Photo by {author}", y + side + 36, 44, "italic", MINT, center=True)
        else:
            device = self.phone()
            self.canvas.alpha_composite(device, ((self.w - device.width) // 2, y - 14))
        if scene["title"].strip().casefold() == "faunamap" and scene["line"]:
            self.fit_text(scene["line"], round(0.666 * self.h), 91, "title", center=True, lines=2)
        else:
            y = self.fit_text(scene["title"], round(0.666 * self.h), 96, "title", center=True)
            self.fit_text(scene["line"], y + 24, 46, lines=2, center=True, color=MINT)

    def layer(self, i):
        self.canvas = Image.new("RGBA", self.size)
        self.pen = ImageDraw.Draw(self.canvas)
        scene = self.scenes[i]
        if i == len(self.scenes) - 1:
            self.invitation(scene)
        elif self.format == PHOTO and i == 0:
            self.paper(scene)
        elif self.hidden(i):
            self.listening(i, scene)
        else:
            self.feature(i, scene)
        return self.canvas.resize(self.output, RESAMPLE)

    def base(self, i):
        if self.hidden(i):
            return forest(self.size)
        if i == len(self.scenes) - 1:
            original = open_rgb(self.path(i))
            return crop(original, self.size, self.scenes[i]).filter(ImageFilter.GaussianBlur(65))
        if self.format == PHOTO and i == 0:
            box = self.paper_box()
            im = Image.new("RGB", self.size, PAPER)
            target = box[2] - box[0], box[3] - box[1]
            im.paste(crop(open_rgb(self.path(i)), target, self.scenes[i]), box)
            return im
        return None

    def background(self, i, work):
        frame = self.base(i)
        if frame is None:
            return self.path(i)
        path = work / f"base{i}.png"
        frame.save(path)
        return path

    def camera(self, i):
        scene = self.scenes[i]
        if self.format == PHOTO and i == 0:
            return scene | {
                "focus_x": 50,
                "focus_y": 50,
                "motion": "in" if scene.get("motion", "auto") == "auto" else scene["motion"],
            }
        return scene

    def counter(self, seconds, elapsed):
        remaining = max(0, 1 - elapsed / seconds)
        return dial(round(660 * self.scale), remaining, str(max(1, math.ceil(seconds - elapsed))))

    def countdown(self, i):
        return self.format == QUIZ and i == 1

    def counter_input(self, work, seconds):
        for frame in range(math.ceil(seconds * DIAL_FPS)):
            self.counter(seconds, frame / DIAL_FPS).save(
                work / f"ring-{frame:04d}.png", compress_level=1
            )
        return ["-threads", "1", "-framerate", DIAL_FPS, "-i", work / "ring-%04d.png"]

    def counter_filters(self, channel, seconds, fps):
        x, y = self.counter_pos()
        return [
            (
                f"[{channel}:v]format=rgba,fps={fps},fade=t=in:st=0:d=0.25:alpha=1,"
                f"fade=t=out:st={seconds - 0.2:.6f}:d=0.2:alpha=1[ring]"
            ),
            (
                f"[dialbase][ring]overlay=eof_action=pass:repeatlast=0:x={x}:y={y}:"
                f"format=yuv444,format=yuv444p,settb=1/{fps},setpts=N,fps={fps}[v1]"
            ),
        ]

    def counter_pos(self):
        return round(self.output[0] / 2 - 330 * self.scale), round(
            self.output[1] * 0.397 - 330 * self.scale
        )


def preview(root, index=1, width=540, height=960):
    """Render a one-based proof from an existing production's metadata and assets."""
    root = Path(root)
    scenes = load(root / "montage.json")
    project = load(root / "project.json")
    board = (
        load(root / "storyboard.json")
        if (root / "storyboard.json").is_file()
        else {"scenes": scenes}
    )
    rows = []
    for filename in ("draft.json", "edit.json"):
        if (root / filename).is_file():
            rows = load(root / filename)["scenes"]
            break
    photos = load(root / "sources.json") if (root / "sources.json").is_file() else []
    for j, s in enumerate(scenes):
        if rows:
            s.update(
                {k: v for k, v in rows[j].items() if k in ("focus_x", "focus_y", "text_position")}
            )
        s["photo"] = photos[j] if photos else {"file": s["file"]}
    art = Artwork(root, project, board, scenes, width, height)
    i = index - 1
    photo = art.base(i)
    frame = crop(photo if photo is not None else open_rgb(art.path(i)), art.output, art.camera(i))
    out = Image.alpha_composite(frame.convert("RGBA"), art.layer(i))
    if art.format == QUIZ and i == 1:
        seconds = scenes[i].get("frames", 300) / 30
        out.alpha_composite(art.counter(seconds, seconds * 0.3), art.counter_pos())
    return out.convert("RGB")
