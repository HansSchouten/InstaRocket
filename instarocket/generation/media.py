"""Find and select images, build the contact sheet and export a credited post."""

import json
import math

import requests
from PIL import Image, ImageDraw, ImageFont, ImageOps

from instarocket.rendering.video import H, W
from instarocket.storage import load, save

from .providers import allowed, commons, download, openverse, rank, wordpress


def graphic_edit():
    return {"choice": None, "focus_x": 50, "focus_y": 50}


def find(log, shot, used):
    assets = log.root / "assets"
    project = load(log.root / "project.json")
    frame = project.get("width", W), project.get("height", H)
    path = assets / f"{shot['id']:02}-choices.json"
    photos = []
    seen = set()
    reusable = {}
    tried = set()
    for provider, query in [
        (commons, shot["query"]),
        (wordpress, shot["alternate"]),
        (commons, shot["alternate"]),
        (openverse, shot["alternate"]),
        (openverse, shot["query"]),
    ]:
        if (provider, query) in tried:
            continue
        tried.add((provider, query))
        log.event("photo_search", provider=provider.__name__, query=query)
        try:
            results = list(provider(query))
        except (requests.RequestException, ValueError, KeyError) as exc:
            log.event("source_error", message=str(exc))
            continue
        log.event("photo_results", count=len(results), candidates=results)
        for p in sorted(results, key=lambda x: rank(x, shot["query"], frame), reverse=True):
            if (
                not allowed(p["url"])
                or not p["author"]
                or not p["page"]
                or not p["title"]
                or p["url"] in seen
            ):
                continue
            seen.add(p["url"])
            if p["url"] in used:
                # Prefer variety without discarding the only relevant result for this shot.
                reusable[p["url"]] = used[p["url"]]
                continue
            p["file"] = f"{shot['id']:02}-{len(photos) + 1}.jpg"
            try:
                download(p, assets / p["file"])
            except (
                requests.RequestException,
                ValueError,
                OSError,
                Image.DecompressionBombError,
            ) as exc:
                log.event("download_error", url=p["url"], message=str(exc))
                if "429" in str(exc):
                    break
                continue
            photos.append(p)
            log.event("download", **p)
            if len(photos) >= 4:
                break
        if len(photos) >= 2 or (photos and provider == wordpress):
            break
    if not photos:
        photos = [p.copy() for p in list(reusable.values())[:4]]
        if not photos:
            return []
    save(path, photos)
    return photos


def collect(log, board):
    from .codex import image

    project = load(log.root / "project.json")
    rows = [[] for _ in board["scenes"]]
    extra = project.get("max_extra_ai", 2) if project["mode"] == "hybrid" else 0
    extra -= sum(
        (log.root / "assets" / f"{s['id']:02}.png").is_file()
        for s in board["scenes"] if s["source"] == "web"
    )
    used = {}
    searches = {}
    for index, s in enumerate(board["scenes"]):
        if s["source"] == "graphic":
            continue
        target = log.root / "assets" / f"{s['id']:02}.png"
        cached = target.with_name(f"{s['id']:02}-choices.json")
        choices = []
        if s["source"] == "web":
            if project["mode"] == "hybrid" and target.is_file():
                s["source"] = "ai"
                rows[index] = [{"title": "AI · " + s["subject"], "file": target.name}]
                continue
            query = tuple(" ".join(s[k].casefold().split()) for k in ("query", "alternate"))
            if cached.exists():
                choices = load(cached)
                if choices and all((target.parent / p["file"]).is_file() for p in choices):
                    searches[query] = rows[index] = choices
                    used.update({p["url"]: p for p in choices})
                    continue
            if query in searches:
                # Reuse search results only. The choice and crop belong to each scene.
                rows[index] = [photo.copy() for photo in searches[query]]
                save(cached, rows[index])
                continue
            with log.track("Foto's · " + s["query"]):
                print(f"     {s['query']}", flush=True)
                choices = find(log, s, used)
                if choices:
                    searches[query] = choices
                used.update({p["url"]: p for p in choices})
                if not choices:
                    if extra <= 0:
                        raise ValueError(
                            f"Geen geschikte foto voor {s['query']}. Probeer later opnieuw of pas de zoekopdracht in storyboard.json aan."
                        )
                    log.event("fallback", source="ai", cached=False)
            if not choices:
                extra -= 1
                s["source"] = "ai"
                with log.track(f"Vervangend AI-beeld {s['id']:02} · {s['query']}", ai=True):
                    style = ""
                    if template := project.get("blueprint"):
                        layout = template["scenes"][s["id"] - 1]
                        style = (
                            "Visual direction: "
                            + json.dumps(
                                {
                                    "style": template.get("instructions", ""),
                                    "palette": layout.get("palette", []),
                                },
                                ensure_ascii=False,
                            )
                        )
                    image(
                        log,
                        f"{s['subject']}. {s['query']}. {style} {s.get('visual', '')}",
                        target,
                    )
        if not choices:
            choices = [{"title": "AI · " + s["subject"], "file": target.name}]
        rows[index] = choices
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


def export(root, board, candidates, selection):
    review = load(root / "review.json") if (root / "review.json").exists() else {}
    scenes, credits = [], []
    seen = set()
    for scene, choices, row in zip(board["scenes"], candidates, selection["scenes"], strict=True):
        photo = None
        if scene["source"] != "graphic":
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
