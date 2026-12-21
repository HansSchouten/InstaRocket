"""Stateless scene composition shared by the timeline and final video."""

from functools import lru_cache

import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageFont


def scene_spec(specs, uid):
    if specs:
        return specs[uid - 1]
    return {"layout": "cover" if uid == 1 else "standard", "transition": "fade"}


def graphic(size, palette):
    colors = palette or ("#303640", "#101116")
    if len(colors) == 1:
        return Image.new("RGB", size, colors[0])
    rgb = np.array([ImageColor.getrgb(color) for color in colors], dtype=np.float32)
    y, x = np.mgrid[0:1:256j, 0:1:256j]
    t = (0.25 * x + 0.75 * y)[..., None]
    field = rgb[0] + (rgb[1] - rgb[0]) * t * t * (3 - 2 * t)
    if len(rgb) == 3:
        glow = np.exp(-3.2 * ((x - 0.94) ** 2 + (y + 0.03) ** 2))
        field += (rgb[2] - field) * glow[..., None]
    return Image.fromarray(np.rint(field).astype("uint8")).resize(size, Image.Resampling.BICUBIC)


@lru_cache(maxsize=64)
def font(size, face):
    families = {
        "display": ("georgia.ttf", "DejaVuSerif.ttf"),
        "italic": ("georgiai.ttf", "DejaVuSerif-Italic.ttf"),
        "bold": ("arialbd.ttf", "DejaVuSans-Bold.ttf"),
        "body": ("segoeui.ttf", "DejaVuSans.ttf"),
    }
    for filename in families[face]:
        try:
            return ImageFont.truetype(filename, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _fit(text, face, size, limit, max_lines):
    """Keep words together and avoid a single orphan at the end of a two-line title."""
    words = text.split()
    while True:
        f = font(size, face)
        lines = []
        for word in words:
            if lines and f.getlength(lines[-1] + " " + word) <= limit:
                lines[-1] += " " + word
            else:
                lines.append(word)
        if len(lines) <= max_lines and all(f.getlength(line) <= limit for line in lines):
            break
        if size == 1:
            break
        size = max(1, round(size * 0.93) - 1)
    if len(lines) == 2:
        options = [(" ".join(words[:i]), " ".join(words[i:])) for i in range(1, len(words))]
        lines = min(options, key=lambda pair: max(map(f.getlength, pair)))
    return f, lines


def _luma(color):
    r, g, b = ImageColor.getrgb(color)
    return 0.213 * r + 0.715 * g + 0.072 * b


def _veil(layer, position, top, bottom):
    """A smooth local shadow, fully transparent away from the copy."""
    ramp = Image.new("L", (1, layer.height))
    fade = 0.32 * layer.height
    values = []
    for y in range(layer.height):
        distance = max(0, top - y if position != "top" else 0,
                       y - bottom if position != "bottom" else 0)
        t = min(1, distance / fade)
        values.append(round(177 * (1 - t * t * (3 - 2 * t))))
    ramp.putdata(values)
    layer.paste((7, 9, 14, 255), (0, 0, *layer.size))
    layer.putalpha(ramp.resize(layer.size))


def _typography(layer, spec, scene, has_media):
    layout = spec["layout"]
    if layout == "clean" or spec.get("screen_mode") == "off":
        return
    width, height = layer.size
    unit = min(width, height) / 1080
    palette = spec.get("palette", [])
    on_light = bool(palette) and not has_media and min(map(_luma, palette)) > 152
    centered = layout != "standard"
    boxed = layout == "caption"
    position = scene.get("text_position", spec.get("text_position", "auto"))
    if position == "auto" or layout == "countdown":
        position = "center" if layout in {"center", "quote"} else "bottom"
    limit = round(min(width * (0.78 if boxed else 0.85), 1440 * unit))
    ink = "#13161d" if on_light and not boxed else "#fcfcfb"
    accent = next((c for c in palette if has_media and _luma(c) > 160), ink)
    face, size = {
        "cover": ("display", 133),
        "standard": ("bold", 92),
        "quote": ("italic", 100),
        "center": ("bold", 112),
        "caption": ("bold", 58),
        "countdown": ("bold", 72),
    }[layout]
    entries = [
        (spec.get("kicker", ""), "bold", 30, 1, accent),
        (scene["title"], face, size, 2, ink),
        (scene["line"], "body", 46, 2 if layout == "countdown" else 3, ink),
    ]
    block, total = [], 0
    for value, face, size, count, color in entries:
        if not value.strip():
            continue
        f, lines = _fit(value, face, round(size * unit), limit, count)
        if block:
            total += round(25 * unit)
        for i, line in enumerate(lines):
            if i:
                total += round(f.size * 0.22)
            block.append((line, f, total, color))
            total += f.getbbox(line, anchor="lt")[3]
    if not block:
        return
    top = round({"top": height * 0.115, "center": (height - total) / 2,
                 "bottom": height * 0.86 - total}[position])
    if layout == "countdown":
        top = max(top, round(height * 0.377 + min(width, height) * 0.24))
    x = width // 2 if centered else round(0.075 * width)
    draw = ImageDraw.Draw(layer)
    if boxed:
        half = max(f.getlength(line) for line, f, _, _ in block) / 2 + 34 * unit
        draw.rounded_rectangle(
            (x - half, top - 25 * unit, x + half, top + total + 25 * unit),
            radius=17 * unit, fill=(9, 11, 16, 215),
        )
    elif has_media or (palette and not on_light and max(map(_luma, palette)) > 125):
        _veil(layer, position, top, top + total)
    for line, f, offset, color in block:
        draw.text((x, top + offset), line, font=f, anchor="mt" if centered else "lt", fill=color)


def overlay(spec, scene, width, height, has_media):
    """Return one transparent layer and whether to composite time-varying digits."""
    layer = Image.new("RGBA", (width, height))
    _typography(layer, spec, scene, has_media)
    counter = spec["layout"] == "countdown"
    if counter:
        x, y = width / 2, height * 0.377
        r = 0.19 * min(width, height)
        ImageDraw.Draw(layer).ellipse(
            (x - r, y - r, x + r, y + r), fill=(9, 11, 16, 185),
            outline=(255, 255, 255, 220), width=max(1, round(r * 0.018)),
        )
    return layer, counter


def digits(width, height, label):
    r = 0.19 * min(width, height)
    edge = round(r) * 2
    frame = Image.new("RGBA", (edge, edge))
    f = font(round(min(0.96, 2.45 / len(label)) * r), "bold")
    ImageDraw.Draw(frame).text((edge / 2, edge / 2), label, font=f, fill="white", anchor="mm")
    return frame
