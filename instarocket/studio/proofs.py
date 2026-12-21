"""Per-scene previews of the same layers used by the video encoder."""

import base64
import json
from functools import lru_cache
from io import BytesIO

from PIL import Image

from instarocket.rendering.layers import graphic, overlay, scene_spec
from instarocket.rendering.video import H, W


def _data_url(image):
    buf = BytesIO()
    image.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


@lru_cache(maxsize=128)
def _layers(width, height, encoded, has_media):
    spec, scene = json.loads(encoded)
    scale = min(800 / width, 800 / height, 1)
    size = round(width * scale), round(height * scale)
    # Typeset at export resolution to preserve line breaks and font metrics.
    layer, counter = overlay(spec, scene, width, height, has_media)
    if layer.getbbox():
        layer = layer.resize(size, Image.Resampling.LANCZOS)
    else:
        layer = layer.crop((0, 0, 1, 1))
    return {
        "layer": _data_url(layer),
        "background": "" if has_media else _data_url(graphic(size, spec.get("palette"))),
        "counter": counter,
        "uses_media": has_media,
    }


def proofs(studio, draft, library):
    project = studio.project
    specs = (project.get("blueprint") or {}).get("scenes")
    results = []
    for row in draft["scenes"]:
        style = scene_spec(specs, row["uid"])
        keys = ("layout", "screen_mode", "text_position", "kicker", "palette")
        spec = {k: style[k] for k in keys if k in style}
        copy = {k: row[k] for k in ("title", "line", "text_position") if k in row}
        results.append(
            _layers(
                project.get("width", W), project.get("height", H), json.dumps([spec, copy]),
                row["file"] is not None,
            )
        )
    return results
