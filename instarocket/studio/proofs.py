"""Cache small versions of the film's own artwork for the interactive Studio canvas."""

import base64
import json
from functools import lru_cache
from io import BytesIO

from instarocket.faunamap.artwork import Artwork


def _data_url(image, fmt):
    buf = BytesIO()
    image.save(buf, format=fmt, quality=86)
    return f"data:image/{fmt.lower()};base64," + base64.b64encode(buf.getvalue()).decode("ascii")


class _Proof(Artwork):
    def path(self, index):
        return self.scenes[index]["asset_path"]


@lru_cache(maxsize=32)
def _layers(root, encoded, index):
    project, board, rows = json.loads(encoded)
    scale = min(480 / project["width"], 740 / project["height"], 1)
    w, h = round(project["width"] * scale), round(project["height"] * scale)
    art = _Proof(root, project, board, rows, w, h)
    bg = art.base(index)
    return {
        "layer": _data_url(art.layer(index), "PNG"),
        "background": _data_url(bg.resize((w, h)), "JPEG") if bg else "",
        "counter": art.countdown(index),
    }


def proofs(studio, draft, library):
    project = {k: studio.project[k] for k in ("width", "height")}
    project.update(blueprint={"format": studio.format}, fauna=studio.project.get("fauna"))
    rows = []
    for scene in draft["scenes"]:
        file = scene["file"]
        meta = library[file]
        path = studio.source(file, meta)
        rows.append(
            {
                **scene,
                "photo": {k: meta.get(k) for k in ("file", "author")},
                "asset_path": str(path),
            }
        )
    board = {
        "scenes": [
            {k: s.get(k) for k in ("place", "scientific", "species_en")}
            for s in studio.board["scenes"]
        ]
    }
    result = []
    for i, row in enumerate(rows):
        # The cover and app screen can also show thumbnails from other scenes.
        context = [
            s
            if j == i
            else {
                "asset_path": s["asset_path"],
                "photo": s["photo"],
                "focus_x": s["focus_x"],
                "focus_y": s["focus_y"],
            }
            for j, s in enumerate(rows)
        ]
        result.append(_layers(studio.original, json.dumps([project, board, context]), i))
    return result
