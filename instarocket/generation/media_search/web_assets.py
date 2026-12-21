"""Fetch public media without giving the model or page access to local hosts."""

import ipaddress
import json
import re
import socket
import ssl
from contextlib import closing
from html.parser import HTMLParser
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from io import BytesIO
from pathlib import Path
from time import monotonic
from urllib.parse import quote, urljoin, urlsplit

from PIL import Image, ImageOps

from .providers import HEADERS, MAX_BYTES, check_status, slot

_HTML = {"text/html", "application/xhtml+xml"}
_DECORATION = re.compile(r"(?:^|[\W_])(logo|favicon|avatar|sprite|icon|placeholder)(?:[\W_]|$)", re.I)
_TLS = ssl.create_default_context()


def _endpoint(url):
    uri = urlsplit(url)
    host = (uri.hostname or "").encode("idna").decode("ascii").lower().rstrip(".")
    if (
        uri.scheme not in ("http", "https") or uri.username is not None
        or not re.fullmatch(r"[a-z0-9.:-]+", host) or not ("." in host or ":" in host)
        or host.endswith((".localhost", ".local", ".internal"))
    ):
        raise ValueError("Een openbare HTTP(S)-bron is vereist.")
    port = uri.port if uri.port is not None else (443 if uri.scheme == "https" else 80)
    records = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    for _, _, _, _, addr in records:
        ip = ipaddress.ip_address(addr[0])
        if not ip.is_global or ip.is_multicast or ip.is_reserved or getattr(ip, "is_site_local", False):
            raise ValueError(f"{host} verwijst naar een niet-openbaar adres.")
    return uri, host, port, records


def _connect(host, port, records, secure):
    # Connect to the checked sockaddr. Keep the DNS name for the Host header, SNI
    # and certificate verification, with no second lookup or environment proxy.
    error = OSError(f"Geen verbinding met {host}")
    deadline = monotonic() + 10
    for family, kind, proto, _, addr in records:
        remaining = deadline - monotonic()
        if remaining <= 0:
            break
        conn = HTTPSConnection(host, port, context=_TLS) if secure else HTTPConnection(host, port)
        conn.auto_open = False
        try:
            conn.sock = socket.socket(family, kind, proto)
            conn.sock.settimeout(remaining)
            conn.sock.connect(addr)
            if secure:
                conn.sock = _TLS.wrap_socket(conn.sock, server_hostname=host)
            return conn
        except OSError as exc:
            conn.close()
            error = exc
    raise error


def fetch_asset(url, *, media="image", max_bytes=MAX_BYTES):
    for _ in range(6):
        uri, host, port, records = _endpoint(url)
        target = (uri.path or "/") + ("?" + uri.query if uri.query else "")
        with slot(host), closing(_connect(host, port, records, uri.scheme == "https")) as conn:
            conn.request("GET", quote(target, safe="/%?&=:+,;@!$'()*~-"), headers=HEADERS)
            with conn.getresponse() as response:
                status, headers = response.status, response.headers
                check_status(host, status, headers)
                if status in (301, 302, 303, 307, 308) and headers.get("Location"):
                    url = urljoin(url, headers["Location"])
                    continue
                mime = headers.get_content_type()
                if status != 200 or not (
                    mime in _HTML or mime.startswith(media + "/") or mime == "application/octet-stream"
                    or (media == "audio" and mime in ("application/ogg", "application/x-flac", "application/mp4"))
                ):
                    raise ValueError(f"{host} gaf HTTP {status} ({mime})")
                limit = 2 * 1024**2 if mime in _HTML else max_bytes
                if response.length is not None and response.length > limit:
                    raise ValueError(f"Bestand van {host} is te groot.")
                body = response.read(limit + 1)
                if len(body) > limit:
                    raise ValueError(f"Bestand van {host} is te groot.")
                return url, mime, body
    raise ValueError("Te veel doorverwijzingen bij het ophalen van het bestand.")


def _image_urls(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from _image_urls(item)
    elif isinstance(value, dict):
        yield from _image_urls(value.get("contentUrl") or value.get("url"))


class _Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.images = []
        self.main = ""
        self.score = (False, -1)
        self.structured = False

    def handle_starttag(self, tag, attrs):
        a = {key: value or "" for key, value in attrs}
        if tag == "script":
            self.structured = a.get("type") == "application/ld+json"
        elif tag == "meta":
            key = a.get("property") or a.get("name") or a.get("itemprop", "")
            if key.lower() in (
                "og:image", "og:image:url", "og:image:secure_url", "twitter:image", "twitter:image:src", "image"
            ):
                self.images.append(a.get("content", ""))
        elif tag == "link" and "image_src" in a.get("rel", "").split():
            self.images.append(a.get("href", ""))
        elif tag == "img":
            src = a.get("data-src") or a.get("src")
            label = " ".join(a.get(k, "") for k in ("alt", "class", "id"))
            if not src or src.startswith("data:") or _DECORATION.search(label + " " + src):
                return
            width = re.match(r"\d{1,6}", a.get("width", ""))
            featured = re.search(r"hero|featured|main[-_ ]?(photo|image)", label, re.I)
            score = (bool(featured), int(width[0]) if width else 0)
            if score > self.score:
                self.score, self.main = score, src
            elif score == self.score and src != self.main:
                self.main = ""

    def handle_endtag(self, tag):
        if tag == "script":
            self.structured = False

    def handle_data(self, data):
        if not self.structured:
            return
        try:
            doc = json.loads(data)
            nodes = doc if isinstance(doc, list) else [doc]
            for item in nodes:
                if isinstance(item, dict):
                    if isinstance(item.get("@graph"), list):
                        nodes.extend(item["@graph"])
                    image = item if item.get("@type") == "ImageObject" else item.get("image")
                    self.images.extend(_image_urls(image or item.get("primaryImageOfPage")))
        except (ValueError, RecursionError):
            pass


def _decode(body):
    try:
        with Image.open(BytesIO(body), formats=("JPEG", "PNG", "WEBP", "AVIF", "GIF", "TIFF", "BMP")) as image:
            if image.width * image.height > Image.MAX_IMAGE_PIXELS:
                raise ValueError("De foto is te groot om veilig te openen.")
            image.load()
            # Renderers expect a single still JPEG, even for an animated source.
            if image.format != "JPEG" or image.getexif().get(274, 1) != 1:
                ImageOps.exif_transpose(image, in_place=True)
                result = BytesIO()
                image.convert("RGB").save(result, "JPEG", quality=95)
                body = result.getvalue()
            return body, image.size
    except (Image.DecompressionBombError, SyntaxError, EOFError, OverflowError) as exc:
        raise ValueError("De foto kon niet worden gedecodeerd.") from exc


def download_candidate(photo: dict, path: Path, log) -> None:
    """Try the direct file first, then the source page. Never crawl linked pages."""
    page = (photo.get("page") or "").strip()
    direct = (photo.get("url") or "").strip()
    todo = [(url, "") for url in dict.fromkeys((direct, page)) if url]
    seen = set()
    error = ValueError("Geen bruikbare foto op de bronpagina gevonden.")
    while todo:
        url, source = todo.pop(0)
        if url in seen or (source and _DECORATION.search(url)):
            continue
        seen.add(url)
        try:
            final, mime, body = fetch_asset(url)
            seen.add(final)
            if mime in _HTML:
                if not source:
                    parser = _Page()
                    parser.feed(body.decode("utf-8", "replace"))
                    choices = dict.fromkeys(s.strip() for s in [*parser.images, parser.main] if s.strip())
                    # Bound page-driven requests even for a gallery with thousands of thumbnails.
                    todo.extend((urljoin(final, src), final) for src in list(choices)[:5])
                continue
            body, (width, height) = _decode(body)
        except (ValueError, OSError, HTTPException, AssertionError) as exc:
            error = exc if isinstance(exc, (ValueError, OSError)) else ValueError(str(exc))
            if log and todo:
                log.event("download_error", url=url, message=str(exc))
            continue
        if not source and page and page != url:
            try:
                _endpoint(page)
                source = page
            except (ValueError, OSError):
                pass
        path.write_bytes(body)
        photo.update(page=source or final, url=final, width=width, height=height)
        return
    raise error
