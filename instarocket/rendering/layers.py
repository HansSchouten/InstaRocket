"""Stateless scene composition shared by the timeline and final video."""

from functools import lru_cache

import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageFont


STYLE_KEYS = ("layout", "screen_mode", "voice_mode", "kicker", "palette", "transition", "text_position")


def scene_spec(specs, uid, row=None):
    """Resolve a scene independently, also when the editor added it after production."""
    spec = {"layout": "standard", "transition": "fade"}
    if specs and 1 <= uid <= len(specs):
        spec.update(specs[uid - 1])
    if row:
        spec.update({key: row[key] for key in STYLE_KEYS if key in row})
        if ("screen_mode" not in row and spec.get("screen_mode") == "off"
                and any(row.get(k) for k in ("title", "line", "kicker"))):
            spec["screen_mode"] = "fixed"
        if "voice_mode" not in row and spec.get("voice_mode") == "off" and row.get("narration"):
            spec["voice_mode"] = "fixed"
    return spec


def graphic(size, palette):
    colors = palette or ("#303640", "#101116")
    if len(colors) == 1:
        return Image.new("RGB", size, colors[0])
    rgb = np.array([ImageColor.getrgb(color) for color in colors], dtype=np.float32)
    y, x = np.mgrid[0:1:256j, 0:1:256j]
    position = (0.25 * x + 0.75 * y) * (len(rgb) - 1)
    index = np.minimum(position.astype(np.intp), len(rgb) - 2)
    t = (position - index)[..., None]
    field = rgb[index] + (rgb[index + 1] - rgb[index]) * t * t * (3 - 2 * t)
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


def _wrap(text, face, width):
    """Preserve intentional breaks. Split individual words only when they cannot fit."""
    for paragraph in text.splitlines():
        line = ""
        for word in paragraph.split():
            candidate = line + " " + word if line else word
            if face.getlength(candidate) <= width:
                line = candidate
                continue
            if line:
                yield line
            line = ""
            if face.getlength(word) <= width:
                line = word
                continue
            for char in word:
                if line and face.getlength(line + char) > width:
                    yield line
                    line = ""
                line += char
        yield line


def _fit(entries, unit, width, height):
    """Scale the whole text group to the space available, keeping its hierarchy."""
    while True:
        block, total = [], 0
        for value, face, size, color in entries:
            if not value.strip():
                continue
            f = font(max(1, round(size * unit)), face)
            if block:
                total += round(25 * unit)
            for i, line in enumerate(_wrap(value, f, width)):
                if i:
                    total += round(f.size * 0.22)
                block.append((line, f, total, color))
                total += f.getbbox(line, anchor="lt")[3] if line else f.size
        if total <= height or all(f.size == 1 for _, f, _, _ in block):
            return block, total
        unit *= min(0.9, (height / total) ** 0.5)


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
    if spec.get("screen_mode") == "off":
        return
    if layout == "clean":
        layout = "standard"
    width, height = layer.size
    unit = min(width, height) / 1080
    palette = spec.get("palette", [])
    on_light = bool(palette) and not has_media and min(map(_luma, palette)) > 152
    centered = layout != "standard"
    boxed = layout == "caption"
    position = spec.get("text_position", "auto")
    if position == "auto":
        position = "center" if layout in {"center", "quote"} else "bottom"
    limit = max(1, round(width * (0.78 if boxed else 0.85)))
    ink = "#13161d" if on_light and not boxed else "#fcfcfb"
    accent = next((c for c in palette if has_media and _luma(c) > 160), ink)
    face, size = {
        "cover": ("display", 133),
        "standard": ("bold", 92),
        "quote": ("italic", 100),
        "center": ("bold", 112),
        "caption": ("bold", 58),
    }[layout]
    entries = [
        (spec.get("kicker", ""), "bold", 30, accent),
        (scene.get("title", ""), face, size, ink),
        (scene.get("line", ""), "body", 46, ink),
    ]
    upper, lower = height * 0.115, height * 0.86
    block, total = _fit(entries, unit, limit, max(1, lower - upper))
    if not block:
        return
    top = round({"top": upper, "center": (upper + lower - total) / 2, "bottom": lower - total}[position])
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
    """Return the transparent text layer shared by the preview and export."""
    layer = Image.new("RGBA", (width, height))
    _typography(layer, spec, scene, has_media)
    return layer
