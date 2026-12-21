"""Find and select images, build the contact sheet and export a credited post."""

import json
import math

from PIL import Image, ImageDraw, ImageFont, ImageOps

from instarocket.rendering.video import H, W
from instarocket.storage import load, save

from .media_search.photos import search
from .music import credit


def graphic_edit():
    return {"choice": None, "focus_x": 50, "focus_y": 50}


def collect(log, board):
    from .codex import image

    shots = board["scenes"]
    web = [s for s in shots if s["source"] == "web"]
    choices = search(log, web) if web else {}
    rows = []
    count = sum(s["source"] == "ai" for s in shots)
    completed = 0
    for shot in shots:
        key = shot["id"]
        options = choices.get(key, [])
        source = shot["source"]
        if source == "ai":
            target = log.root / "assets" / f"{key:02}.png"
            if not target.is_file():
                try:
                    with log.track(f"Beeld {key:02} · {shot['subject']}", ai=True, scenes=[key],
                                   status=f"Beelden maken ({completed}/{count})"):
                        image(log, "\n".join(filter(None, (shot["image_prompt"], shot.get("visual")))), target)
                except (RuntimeError, ValueError, OSError) as exc:
                    log.event("source_error", provider="AI-beeld", message=str(exc))
            if target.is_file():
                options = [{"title": "AI · " + shot["subject"], "file": target.name}]
                completed += 1
        if source in {"web", "ai"} and not options:
            kind = "Find and use an actual web photograph" if source == "web" else "Create the requested image"
            subject = shot.get("query") or shot.get("image_prompt") or shot["subject"]
            shot.update(source="custom", visual=f"{kind}: {subject}. {shot.get('visual', '')}")
            log.event("progress", message=f"AI werkt het beeld voor scène {key} zelf uit.")
        rows.append(options)
    return rows, contact_sheet(log, rows)


def contact_sheet(log, rows):
    groups = [(i, options) for i, options in enumerate(rows, 1) if options]
    if not groups:
        return None
    with log.track("Contactblad"):
        # Wrap complete scene groups together and bound the image size for long films.
        options = max(len(row) for _, row in groups)
        across = max(1, round(math.sqrt(len(groups) * 252 / (options * 342))))
        down = math.ceil(len(groups) / across)
        scale = min(1, 3584 / max(across * options * 342, down * 252))
        w, h = max(54, int(342 * scale)), max(40, int(252 * scale))
        sheet = Image.new("RGB", (across * options * w, down * h), "#151719")
        draw = ImageDraw.Draw(sheet)
        size = min(18, max(10, h // 7))
        font = ImageFont.load_default(size=size)
        thumbnails = {}
        for r, (scene, choices) in enumerate(groups):
            y = (r // across) * h
            for col, photo in enumerate(choices):
                x = ((r % across) * options + col) * w
                file = photo["file"]
                if file not in thumbnails:
                    with Image.open(log.root / "assets" / file) as raw:
                        raw.draft("RGB", (w, h))
                        thumbnails[file] = ImageOps.contain(
                            ImageOps.exif_transpose(raw), (w - 8, h - size - 10)
                        )
                small = thumbnails[file]
                sheet.paste(small, (x + (w - small.width) // 2, y + 1))
                draw.text(
                    (x + 5, y + h - size - 6),
                    f"{scene:02} / {col + 1}",
                    font=font,
                    fill="#f3eacf",
                )
        sheet_path = log.debug / "choices.jpg"
        sheet.save(sheet_path, quality=91)
        return sheet_path


def export(root, board, candidates, selection, *, music_source=None):
    review = load(root / "review.json") if (root / "review.json").exists() else {}
    scenes, credits = [], []
    seen = set()
    for scene, choices, row in zip(board["scenes"], candidates, selection["scenes"], strict=True):
        photo = None
        if choices:
            if not 1 <= row["choice"] <= len(choices):
                raise ValueError("Verkeerd fotonummer")
            photo = choices[row["choice"] - 1].copy()
            for key, value in review.get("credits", {}).get(photo["file"], {}).items():
                if key in {"title", "author", "license", "license_url", "reviewed_on"}:
                    photo[key] = value
        row = dict(row)
        row["line"] = review.get("lines", {}).get(str(scene["id"]), row["line"])
        scenes.append({**scene, **row, "photo": photo})
        if scene["source"] == "web" and photo["page"] not in seen:
            seen.add(photo["page"])
            credits.append(
                f"{scene['id']:02} · {photo['title']} — {photo['author']} · {photo['page']} · {photo['license']} {photo['license_url']}".strip()
            )
    ai = [str(s["id"]) for s in scenes if s["source"] == "ai"]
    if ai:
        credits.append("AI-beeld via Codex in scène " + ", ".join(ai) + ".")
    if any(s["source"] == "web" for s in scenes):
        credits.insert(0, "Foto’s bijgesneden en geanimeerd. Bronnen en licenties")
    if music_source:
        credits.append(credit(music_source))
    save(root / "sources.json", [s["photo"] for s in scenes])
    caption, tags = selection["caption"].strip(), " ".join(selection["hashtags"])
    body = "\n".join(credits)
    for name, value in {
        "caption": caption,
        "hashtags": tags,
        "credits": body,
        "post": f"{caption}\n\n{tags}\n\n{body}",
    }.items():
        (root / f"{name}.txt").write_text(value + "\n", encoding="utf-8")
    return scenes
