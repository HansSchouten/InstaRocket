"""Research actual photographs on the open web, and keep each usable scene on disk."""

from itertools import batched

import requests

from instarocket.storage import load, save

from .. import codex
from . import discover
from .providers import SourceUnavailable, commons, openverse, rank, wordpress
from .web_assets import download_candidate


def _path(log, shot):
    return log.root / "assets" / f"{shot['id']:02}-choices.json"


def _download(log, shot, candidates, failed):
    path = _path(log, shot)
    photos, seen = [], set()
    for candidate in candidates:
        photo = dict(candidate)
        url = photo.get("url") or photo.get("page")
        if not url or url in seen or url in failed:
            continue
        seen.add(url)
        photo["file"] = f"{shot['id']:02}-{len(photos) + 1}.jpg"
        target = path.parent / photo["file"]
        log.event("progress", message=f"Scène {shot['id']} · {photo.get('title') or 'Foto ophalen'}", url=url)
        try:
            download_candidate(photo, target, log)
        except (ValueError, OSError, SyntaxError, OverflowError) as exc:
            failed[url] = str(exc)
            log.event("download_error", url=url, message=str(exc))
            continue
        if any(other["url"] == photo["url"] for other in photos):
            target.unlink(missing_ok=True)
            continue
        photo["title"] = photo.get("title") or shot["query"]
        photo["author"] = photo.get("author") or "Maker onbekend"
        photo["license"] = photo.get("license") or "Gebruiksrechten controleren"
        photo["license_url"] = photo.get("license_url") or ""
        photos.append(photo)
        save(path, photos)
        log.event("download", **photo)
    return photos


def _catalogues(log, project, shot, failed, offline):
    """An independent recovery path if research or photo links fail."""
    frame = project.get("width", 1080), project.get("height", 1920)
    for query in dict.fromkeys((shot["query"], shot.get("alternate"))):
        if not query:
            continue
        for source in (wordpress, commons, openverse):
            if source in offline:
                continue
            name = source.__name__
            log.event("photo_search", provider=name, query=query)
            try:
                matches = list(source(query, log=log))
                matches.sort(key=lambda p: rank(p, shot["query"], frame), reverse=True)
            except (requests.RequestException, ValueError, KeyError, TypeError, OSError) as exc:
                if isinstance(exc, SourceUnavailable):
                    offline.add(source)
                log.event("source_error", provider=name, message=str(exc))
                continue
            log.event("photo_results", provider=name, count=len(matches), candidates=matches)
            for options in batched(matches, 3):
                if photos := _download(log, shot, options, failed):
                    return photos
    return []


def search(log, shots, *, initial=None):
    """Return options by scene. Only send missing scenes back for further research."""
    project = codex.project_settings(log)
    context = {"frame": codex.frame_description(project), "brief": project.get("prompt")}
    pending, results, offline = [], {}, set()
    for shot in shots:
        path = _path(log, shot)
        saved = load(path) if path.is_file() else []
        photos = [p for p in saved if (path.parent / p["file"]).is_file()]
        if photos:
            results[shot["id"]] = photos
            log.event("cached", message=f"Scène {shot['id']} · opgeslagen webfoto’s hergebruikt")
        else:
            pending.append(shot)

    completed = len(results)

    def status():
        return f"Beelden zoeken ({completed}/{len(shots)})"

    # Batch long films, saving completed scenes before asking for the next group.
    for batch in batched(pending, 8):
        missing = list(batch)
        failed = {s["id"]: {} for s in batch}
        strategies = {s["id"]: set() for s in batch}
        feedback = {}
        while missing:
            briefs = [
                {"kind": "photo", **{k: s.get(k) for k in ("id", "subject", "query", "alternate", "visual")}}
                for s in missing
            ]
            try:
                found = initial or discover(log, briefs, context=context, feedback=feedback, status=status())
                initial = None
            except (RuntimeError, ValueError, KeyError, TypeError, OSError) as exc:
                log.event("source_error", provider="Codex", message=str(exc))
                break
            retry = []
            feedback = {}
            for shot, row in zip(missing, found, strict=True):
                key = shot["id"]
                options = row.get("candidates", [])
                attempts = len(failed[key])
                with log.track(f"Webfoto’s ophalen · scène {key}", scenes=[key], status=status()):
                    log.event("photo_results", provider="Codex", count=len(options), candidates=options)
                    results[key] = _download(log, shot, options, failed[key])
                if results[key]:
                    completed += 1
                    continue
                approach = row.get("next_approach", "").strip()
                # Stop a circular search; let the researcher propose different routes.
                if approach and approach not in strategies[key] and (not strategies[key] or len(failed[key]) > attempts):
                    strategies[key].add(approach)
                    retry.append(shot)
                    feedback[key] = {"next_approach": approach, "failed": failed[key]}
            missing = retry
        for shot in batch:
            key = shot["id"]
            if not results.get(key):
                with log.track(f"Fotobanken raadplegen · scène {key}", scenes=[key], status=status()):
                    results[key] = _catalogues(log, project, shot, failed[key], offline)
                if results[key]:
                    completed += 1
    return results
