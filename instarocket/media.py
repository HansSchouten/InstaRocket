"""Download from known photo hosts only. Preserve the licence evidence with the selection."""

import html
import json
import re
import time
from io import BytesIO
from pathlib import Path
from urllib.parse import urlparse

import requests
from PIL import Image, ImageDraw, ImageFont, ImageOps

from .log import load, save

HEADERS = {"User-Agent": "InstaRocket/0.1 (personal travel video montage)"}
COMMONS = "https://commons.wikimedia.org/w/api.php"
OPENVERSE = "https://api.openverse.org/v1/images/"
MAX_BYTES = 24 * 1024**2
HOSTS = {"upload.wikimedia.org", "live.staticflickr.com", "pd.w.org"}


def fetch(url, **kwargs):
    """Observe Retry-After across subsequent runs, including resumes."""
    cache = Path.home() / ".cache" / "instarocket"
    host = urlparse(url).hostname
    rate = cache / f"{host}.retry"
    if rate.exists() and float(rate.read_text()) > time.time():
        raise ValueError(f"{host} vraagt om een pauze (HTTP 429)")
    r = requests.get(url, headers=HEADERS, **kwargs)
    if r.status_code == 429:
        retry = r.headers.get("Retry-After", "")
        cache.mkdir(exist_ok=True, parents=True)
        rate.write_text(str(time.time() + (int(retry) if retry.isdigit() else 120)))
        r.close()
        raise ValueError(f"{host} vraagt om een pauze (HTTP 429)")
    return r


def plain(s):
    return " ".join(html.unescape(re.sub("<[^>]+>", "", s or "")).split())


def allowed(url):
    u = urlparse(url)
    return u.scheme == "https" and u.hostname in HOSTS and not u.username and not u.port


def commons(query):
    r = fetch(
        COMMONS,
        timeout=(6, 15),
        params={
            "action": "query",
            "generator": "search",
            "gsrsearch": query,
            "gsrnamespace": 6,
            "gsrlimit": 20,
            "prop": "imageinfo",
            "iiprop": "url|extmetadata|size|mime",
            "format": "json",
            "iiextmetadatafilter": "Artist|LicenseShortName|LicenseUrl|Attribution|Restrictions",
        },
    )
    r.raise_for_status()
    data = r.json()
    if "error" in data:
        raise ValueError(data["error"].get("code", "Commons"))
    for entry in sorted(data.get("query", {}).get("pages", {}).values(), key=lambda p: p["index"]):
        if not entry.get("imageinfo"):
            continue
        i = entry["imageinfo"][0]
        if i.get("mime") != "image/jpeg" or i.get("size", 0) > MAX_BYTES:
            continue
        meta = {k: plain(v["value"]) for k, v in i.get("extmetadata", {}).items()}
        if meta.get("Restrictions"):
            continue
        code = meta.get("LicenseShortName", "")
        if not re.fullmatch(r"CC BY [1-4]\.\d|CC0", code):
            continue
        url = meta.get("LicenseUrl", "")
        if code == "CC0":
            url = "https://creativecommons.org/publicdomain/zero/1.0/"
        if not re.match(r"https?://creativecommons\.org/(licenses/by/|publicdomain/zero/)", url):
            continue
        yield {
            "title": entry["title"][5:],
            "author": meta.get("Attribution") or meta.get("Artist"),
            "url": i["url"],
            "page": i["descriptionurl"],
            "license": code,
            "license_url": url,
            "width": i["width"],
            "height": i["height"],
        }


def wordpress(query):
    """Public CC0 WordPress Photo Directory."""
    r = fetch(
        "https://wordpress.org/photos/wp-json/wp/v2/photos",
        timeout=(6, 15),
        params={"search": query, "_embed": "author,wp:featuredmedia", "per_page": 14},
    )
    r.raise_for_status()
    for row in r.json():
        embedded = row.get("_embedded", {})
        if not embedded.get("wp:featuredmedia") or not embedded.get("author"):
            continue
        image = embedded["wp:featuredmedia"][0]
        info = image.get("media_details", {})
        if not info or not image.get("source_url", "").startswith("https://pd.w.org/"):
            continue
        yield {
            "title": plain(row["title"]["rendered"]),
            "author": plain(embedded["author"][0].get("name")),
            "page": row["link"],
            "url": image["source_url"],
            "license": "CC0",
            "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
            "width": info["width"],
            "height": info["height"],
        }


def openverse(query):
    r = fetch(
        OPENVERSE,
        timeout=(6, 15),
        params={"q": query, "license": "cc0,by", "page_size": 20, "mature": "false"},
    )
    r.raise_for_status()
    for entry in r.json()["results"]:
        if entry.get("mature") or entry.get("license") not in {"cc0", "by"}:
            continue
        code = "CC0" if entry["license"] == "cc0" else "CC BY " + str(entry.get("license_version"))
        url = entry.get("license_url") or ""
        if not re.match(r"https?://creativecommons\.org/(licenses/by/|publicdomain/zero/)", url):
            continue
        yield {
            "title": plain(entry.get("title")),
            "author": plain(entry.get("creator")),
            "url": entry.get("url") or "",
            "page": entry.get("foreign_landing_url"),
            "license": code,
            "license_url": url,
            "width": entry.get("width") or 0,
            "height": entry.get("height") or 0,
        }


def rank(photo, query):
    w, h = photo["width"], photo["height"]
    title = photo["title"].lower().replace("_", " ")
    matches = sum(word in title for word in query.lower().split())
    return (
        matches * 0.55
        + min(1.0, h / 1800)
        + min(1.4, h / max(1, w))
        + 0.4 * (photo["license"] == "CC0")
        - 2 * ("panorama" in title)
    )


def download(photo, path):
    with fetch(photo["url"], stream=True, allow_redirects=False, timeout=(5, 12)) as r:
        if r.status_code != 200 or not r.headers.get("Content-Type", "").startswith("image/"):
            raise ValueError(f"HTTP {r.status_code} of geen afbeelding")
        blob = BytesIO()
        for chunk in r.iter_content(chunk_size=65536):
            if blob.tell() + len(chunk) > MAX_BYTES:
                raise ValueError("Bestand is te groot")
            blob.write(chunk)
    blob.seek(0)
    with Image.open(blob, formats=("JPEG", "PNG", "WEBP")) as img:
        if img.width * img.height > 55_000_000 or min(img.size) < 490 or img.height < 670:
            raise ValueError("Ongeschikte resolutie")
        img.verify()
    path.write_bytes(blob.getvalue())


def find(log, shot, used):
    assets = log.root / "assets"
    path = assets / f"{shot['id']:02}-choices.json"
    photos = []
    seen = set(used)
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
        for p in sorted(results, key=lambda x: rank(x, shot["query"]), reverse=True):
            if (
                not allowed(p["url"])
                or not p["author"]
                or not p["page"]
                or not p["title"]
                or p["url"] in seen
                or p["height"] < 670
                or p["width"] < 490
            ):
                continue
            seen.add(p["url"])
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
        return []
    save(path, photos)
    return photos


def collect(log, board):
    from .codex import image
    from .fauna_media import FORMATS, collect_fauna

    project = load(log.root / "project.json")
    if (project.get("blueprint") or {}).get("format") in FORMATS:
        return contact_sheet(log, collect_fauna(log, project, board))
    extra = project.get("max_extra_ai", 2) if project["mode"] == "hybrid" else 0
    extra -= sum(
        (log.root / "assets" / f"{s['id']:02}.png").is_file()
        for s in board["scenes"]
        if s["source"] == "web"
    )
    rows, used = [], set()
    for s in board["scenes"]:
        target = log.root / "assets" / f"{s['id']:02}.png"
        choices = []
        if s["source"] == "web":
            cached = target.with_name(f"{s['id']:02}-choices.json")
            if project["mode"] == "hybrid" and target.is_file():
                s["source"] = "ai"
                rows.append([{"title": "AI · " + s["subject"], "file": target.name}])
                continue
            if cached.exists():
                choices = load(cached)
                if choices and all((target.parent / p["file"]).is_file() for p in choices):
                    rows.append(choices)
                    used.update(p["url"] for p in choices)
                    continue
            with log.track("Foto's · " + s["query"]):
                print(f"     {s['query']}", flush=True)
                choices = find(log, s, used)
                used.update(p["url"] for p in choices)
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
                    style = "Use striking contrasting colours and atmospheric light."
                    if template := project.get("blueprint"):
                        layout = template["scenes"][s["id"] - 1]
                        style = (
                            "Style hints only, keep the subject's natural colours: "
                            + json.dumps(
                                {
                                    "style": template.get("instructions", ""),
                                    "palette": layout.get("palette", []),
                                },
                                ensure_ascii=False,
                            )
                        )
                    image(log, f"{s['subject']}. {s['query']}. {style}", target)
        if not choices:
            choices = [{"title": "AI · " + s["subject"], "file": target.name}]
        rows.append(choices)
    return contact_sheet(log, rows)


def contact_sheet(log, rows):
    with log.track("Contactblad"):
        w, h = 342, 252
        sheet = Image.new("RGB", (max(map(len, rows)) * w, len(rows) * h), "#151719")
        draw = ImageDraw.Draw(sheet)
        font = ImageFont.load_default(size=18)
        thumbnails = {}
        for r, choices in enumerate(rows):
            for col, photo in enumerate(choices):
                file = photo["file"]
                if file not in thumbnails:
                    with Image.open(log.root / "assets" / file) as raw:
                        raw.draft("RGB", (520, 440))
                        thumbnails[file] = ImageOps.contain(
                            ImageOps.exif_transpose(raw), (w - 8, h - 31)
                        )
                small = thumbnails[file]
                sheet.paste(small, (col * w + (w - small.width) // 2, r * h + 1))
                draw.text(
                    (col * w + 15, (r + 1) * h - 26),
                    f"{r + 1:02} / {col + 1}",
                    font=font,
                    fill="#f3eacf",
                )
        sheet_path = log.debug / "choices.jpg"
        sheet.save(sheet_path, quality=91)
        return rows, sheet_path


def export(root, board, candidates, selection):
    review = load(root / "review.json") if (root / "review.json").exists() else {}
    scenes, credits = [], []
    seen = set()
    for scene, choices, row in zip(board["scenes"], candidates, selection["scenes"], strict=True):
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
            if photo.get("audio_credit") and (root / "bird-call.wav").is_file():
                credits.append(photo["audio_credit"])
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
