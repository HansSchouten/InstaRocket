"""Download from known photo hosts only. Preserve the licence evidence with the selection."""

import html
import re
import time
from io import BytesIO
from pathlib import Path
from urllib.parse import urlparse

import requests
from PIL import Image

HEADERS = {"User-Agent": "InstaRocket/0.1 (video production)"}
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


def rank(photo, query, frame):
    w, h = photo["width"], photo["height"]
    title = photo["title"].lower().replace("_", " ")
    matches = sum(word in title for word in query.lower().split())
    sx, sy = w / frame[0], h / frame[1]
    crop = min(sx, sy) / max(sx, sy) if sx and sy else 0
    return (
        matches * 0.55
        + min(1.0, sx, sy)
        + crop
        + 0.4 * (photo["license"] == "CC0")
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
        if img.width * img.height > 55_000_000 or min(img.size) < 128:
            raise ValueError("Ongeschikte resolutie")
        img.verify()
    path.write_bytes(blob.getvalue())
