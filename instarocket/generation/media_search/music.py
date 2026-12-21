"""Search for a backing track, preserve source data and store playable audio."""

import re
import subprocess
from html.parser import HTMLParser
from http.client import HTTPException
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urljoin, urlsplit

from . import discover
from .web_assets import _HTML, fetch_asset

_AUDIO_FILE = re.compile(r"\.(?:mp3|wav|ogg|oga|m4a|opus|flac|aac)(?:$|[?#])", re.I)


class _AudioPage(HTMLParser):
    """Only follow audio assets on the track page, never links to other pages."""

    def __init__(self):
        super().__init__()
        self.urls = []
        self.links = []
        self.in_audio = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "audio":
            self.in_audio = True
        if tag == "audio" or (tag == "source" and self.in_audio):
            self.urls.append(a.get("src"))
        elif tag == "meta" and (a.get("property") or a.get("name")) in (
            "og:audio", "og:audio:url", "og:audio:secure_url",
        ):
            self.urls.append(a.get("content"))
        elif tag == "a" and _AUDIO_FILE.search(a.get("href") or ""):
            self.links.append(a["href"])

    def handle_endtag(self, tag):
        if tag == "audio":
            self.in_audio = False

    def sources(self, page):
        # A collection page can contain unrelated tracks with different credits.
        for group in (self.urls, self.links):
            links = dict.fromkeys(urljoin(page, src) for src in group if src)
            if len({Path(urlsplit(link).path).stem for link in links}) == 1:
                return list(links)
        return []


def convert_audio(body, target):
    # Untrusted media is piped in. Reject playlist demuxers and any attempt to
    # open files or network streams referenced inside the media.
    result = subprocess.run(
        [
            "ffmpeg", "-v", "error", "-nostdin", "-y", "-xerror", "-abort_on", "empty_output",
            "-protocol_whitelist", "pipe", "-format_whitelist",
            "mp3,wav,aiff,flac,ogg,aac,mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,asf",
            "-i", "pipe:0", "-map", "0:a:0", "-map_metadata", "-1", "-map_chapters", "-1",
            "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-ar", "48000", target,
        ],
        input=body, capture_output=True, timeout=180, check=False,
    )
    if result.returncode:
        raise ValueError("Geen afspeelbare muziek. " + result.stderr.decode("utf-8", "replace")[-300:])


def _download(log, track, output, failed):
    page = track["page"]
    if not track["license"]:
        track["license"] = "Gebruiksrechten controleren"
        log.event("warning", message="Gebruiksrechten van de muziek controleren.", title=track["title"])
    todo = [(url, True) for url in (track["url"], page) if url]
    while todo:
        url, inspect = todo.pop(0)
        if url in failed:
            continue
        try:
            final, mime, body = fetch_asset(url, media="audio", max_bytes=128 * 1024**2)
            if mime in _HTML:
                failed[url] = "Geen direct audiobestand."
                if inspect:
                    parser = _AudioPage()
                    parser.feed(body.decode("utf-8", "replace"))
                    todo.extend((link, False) for link in parser.sources(final))
                continue
            convert_audio(body, output)
            return track | {"url": final}
        except (ValueError, OSError, HTTPException, AssertionError, subprocess.TimeoutExpired) as exc:
            failed[url] = str(exc)
            log.event("download_error", url=url, message=str(exc))
    return None


def acquire(log, brief: str, target: Path) -> dict:
    """Search only for audio, preserving the original page and attribution for export."""
    request = {"kind": "audio", "purpose": "background_music", "query": brief}
    failed, strategies, feedback = {}, set(), None
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as temp:
        output = Path(temp) / "track.m4a"
        while True:
            try:
                row, = discover(log, [request], feedback=feedback, status="Muziek zoeken")
            except (RuntimeError, ValueError, OSError, KeyError, TypeError) as exc:
                raise ValueError(f"Achtergrondmuziek zoeken mislukt. {exc}") from exc
            before = len(failed)
            with log.track("Achtergrondmuziek ophalen", status="Muziek ophalen"):
                for candidate in row.get("candidates", []):
                    track = {k: v.strip() for k, v in candidate.items()}
                    log.event("progress", message=f"Muziek ophalen · {track['title']}", url=track["page"])
                    if source := _download(log, track, output, failed):
                        output.replace(target)
                        log.event("progress", message=f"Muziek gekozen · {source['title']}", source=source)
                        return source
            approach = row.get("next_approach", "").strip()
            if not approach or approach in strategies or (strategies and len(failed) == before):
                break
            strategies.add(approach)
            feedback = {"next_approach": approach, "failed": failed}
    raise ValueError("Geen bruikbare achtergrondmuziek gevonden. Bekijk de bronnen in het logboek.")
