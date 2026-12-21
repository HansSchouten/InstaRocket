"""Shared host pacing and optional catalogues for open-web search recovery."""

import html
import math
import os
import re
import sqlite3
import time
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlparse

import requests

HEADERS = {"User-Agent": "InstaRocket/0.1 (video production)"}
COMMONS = "https://commons.wikimedia.org/w/api.php"
OPENVERSE = "https://api.openverse.org/v1/images/"
MAX_BYTES = 24 * 1024**2
CACHE = Path.home() / ".cache" / "instarocket"


class SourceUnavailable(ValueError):
    """A temporary source failure, distinct from a successful empty search."""

    def __init__(self, host, reason, retry_after=None):
        self.host = host
        self.retry_after = retry_after
        message = f"{host} {reason}"
        if retry_after:
            try:
                until = datetime.fromtimestamp(time.time() + retry_after)
                message += f". Probeer het opnieuw vanaf {until:%d-%m %H:%M:%S}"
            except (OSError, OverflowError, ValueError):
                message += ". Probeer het later opnieuw"
        super().__init__(message)


def retry_after(value):
    value = (value or "").strip()
    if not value:
        return None
    try:
        if value.isascii() and value.isdigit():
            seconds = int(value)
            # Reject an unrepresentable delay before persisting a server-supplied timestamp.
            datetime.fromtimestamp(time.time() + seconds)
            return seconds
        until = parsedate_to_datetime(value)
        if until.tzinfo is None:
            until = until.replace(tzinfo=UTC)
        return max(0, math.ceil(until.timestamp() - time.time()))
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def _cache_path(host, suffix):
    # Keep existing DNS-based pauses. Arbitrary host text must never become a path.
    host = host.rstrip(".").casefold()
    if not re.fullmatch(r"[a-z0-9][a-z0-9.\-]{0,120}", host) or (
        os.name == "nt" and os.path.isreserved(host)
    ):
        host = sha256(host.encode()).hexdigest()
    return CACHE / f"{host}.{suffix}"


def cooldown(host):
    """Seconds until the host accepts requests again, shared by all projects."""
    try:
        return max(0, math.ceil(float(_cache_path(host, "retry").read_text()) - time.time()))
    except (FileNotFoundError, ValueError, OverflowError):
        return 0


@contextmanager
def slot(host):
    """An OS-released lock limits a host to one in-flight request across workers."""
    if wait := cooldown(host):
        raise SourceUnavailable(host, "heeft een wachttijd ingesteld", wait)
    CACHE.mkdir(exist_ok=True, parents=True)
    with closing(sqlite3.connect(_cache_path(host, "sqlite3"), timeout=15)) as db:
        try:
            db.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as exc:
            raise SourceUnavailable(host, "is nog bezig met een ander verzoek") from exc
        # A previous request may have received a 429 while we were waiting.
        if wait := cooldown(host):
            raise SourceUnavailable(host, "heeft een wachttijd ingesteld", wait)
        time.sleep(0.3)
        yield


def _unavailable(host, reason, headers, *, throttled=False):
    wait = retry_after(headers.get("Retry-After"))
    if throttled and wait is None:
        wait = 120
    if wait:
        _cache_path(host, "retry").write_text(str(time.time() + wait))
    raise SourceUnavailable(host, reason, wait)


def check_status(host, status, headers):
    """Apply a server pause while holding the host slot, before reading the body."""
    if status in (408, 429, 500, 502, 503, 504):
        _unavailable(host, f"is tijdelijk niet beschikbaar (HTTP {status})", headers, throttled=status == 429)


def _response(url, host, **kwargs):
    with requests.get(url, headers=HEADERS, allow_redirects=False, **kwargs) as response:
        check_status(host, response.status_code, response.headers)
        response.raise_for_status()
        data = response.json()
    # MediaWiki can report overload in an otherwise successful HTTP response.
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        code = data["error"].get("code", "onbekende fout")
        if code in ("cirrussearch-too-busy-error", "maxlag", "readonly", "ratelimited"):
            _unavailable(host, f"is overbelast ({code})", response.headers, throttled=code == "ratelimited")
        raise ValueError(f"{host} gaf een fout bij het zoeken ({code})")
    return data


def fetch(url, *, log=None, **kwargs):
    """Retry transient failures outside the host lock. Skip long server pauses."""
    host = urlparse(url).hostname
    for attempt, delay in enumerate((1, 3, None), 1):
        with slot(host):
            try:
                return _response(url, host, **kwargs)
            except SourceUnavailable as exc:
                error = exc
            except (requests.Timeout, requests.ConnectionError, requests.exceptions.ChunkedEncodingError):
                error = SourceUnavailable(host, "reageert niet of verbrak de verbinding")
        if delay is None or (error.retry_after or 0) > 4:
            raise error
        delay = max(delay, error.retry_after or 0)
        if log is not None:
            log.event("source_retry", host=host, message=str(error), seconds=delay, attempt=attempt + 1)
        time.sleep(delay)


def plain(s):
    return " ".join(html.unescape(re.sub("<[^>]+>", "", s or "")).split())


def commons(query, log=None):
    data = fetch(
        COMMONS,
        log=log,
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
    for entry in sorted(data.get("query", {}).get("pages", {}).values(), key=lambda p: p["index"]):
        if not entry.get("imageinfo"):
            continue
        i = entry["imageinfo"][0]
        if not i.get("mime", "").startswith("image/") or i.get("size", 0) > MAX_BYTES:
            continue
        meta = {k: plain(v["value"]) for k, v in i.get("extmetadata", {}).items()}
        code = " · ".join(filter(None, (meta.get("LicenseShortName"), meta.get("Restrictions"))))
        url = meta.get("LicenseUrl", "")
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


def wordpress(query, log=None):
    """Public CC0 WordPress Photo Directory."""
    rows = fetch(
        "https://wordpress.org/photos/wp-json/wp/v2/photos",
        log=log,
        timeout=(6, 15),
        params={"search": query, "_embed": "author,wp:featuredmedia", "per_page": 14},
    )
    for row in rows:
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


def openverse(query, log=None):
    data = fetch(
        OPENVERSE,
        log=log,
        timeout=(6, 15),
        params={"q": query, "page_size": 20, "mature": "false"},
    )
    for entry in data["results"]:
        if entry.get("mature"):
            continue
        key = (entry.get("license") or "").upper()
        code = (("CC " if key.startswith("BY") else "") + key + " " + str(entry.get("license_version") or "")).strip()
        url = entry.get("license_url") or ""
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
