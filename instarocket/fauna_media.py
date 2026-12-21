"""Source credited community observations, species photographs and real bird calls."""

import csv
import json
import os
import re
import subprocess
import tempfile
import unicodedata
import wave
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from functools import lru_cache
from io import BytesIO
from itertools import islice, pairwise
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np
import requests
from PIL import Image, ImageFilter, ImageOps, ImageStat

from . import media
from .fauna import COUNTRY, PHOTO, QUIZ
from .log import load, save

FORMATS = {COUNTRY, QUIZ, PHOTO}
API_HOST = "api.faunamap.app"
CDNS = {"faunamap.ams3.cdn.digitaloceanspaces.com", "faunamap.ams3.digitaloceanspaces.com"}
INAT = {"static.inaturalist.org", "inaturalist-open-data.s3.amazonaws.com"}
BROKEN = (OSError, ValueError, KeyError, TypeError, csv.Error, Image.DecompressionBombError)


def _library():
    return Path(
        os.environ.get("INSTAROCKET_FAUNA_ROOT")
        or Path(__file__).resolve().parents[2] / "InstaPipeline"
    )


def _plain(value):
    return " ".join(str(value or "").split())[:160]


def _key(value):
    s = unicodedata.normalize("NFKD", _plain(value)).casefold()
    return " ".join(
        re.findall(r"\w+", "".join(c for c in s if not unicodedata.combining(c)).replace("_", " "))
    )


def _valid(url, hosts):
    try:
        u = urlsplit(url)
        return (
            u.scheme == "https"
            and u.hostname in hosts
            and u.port in (None, 443)
            and u.username is None
            and not u.fragment
        )
    except ValueError:
        return False


def _file(root, relative):
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()) or path.stat().st_size > media.MAX_BYTES:
        raise ValueError("Ongeldig mediabestand.")
    return path.read_bytes()


def _get(url, hosts, params=None, limit=media.MAX_BYTES):
    """Bound downloads and never send a configured URL through a redirect."""
    if not _valid(url, hosts):
        raise ValueError("Ongeldige mediabron.")
    with requests.get(
        url,
        params=params,
        headers=media.HEADERS,
        timeout=(5, 12),
        allow_redirects=False,
        stream=True,
    ) as response:
        if response.status_code != 200:
            raise ValueError("Bron tijdelijk niet beschikbaar.")
        data = bytearray()
        for chunk in response.iter_content(64 * 1024):
            data.extend(chunk)
            if len(data) > limit:
                raise ValueError("Mediabestand te groot.")
    return bytes(data)


@lru_cache(maxsize=2)
def _taxonomy(path, mtime):
    taxa = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["category"] != "species" or row.get("deleted_at") not in (None, "", "NULL"):
                continue
            item = (row["name_sci"], row["name_en"], row["name_nl"], row.get("names"))
            taxa[row["id"]] = taxa[row["name_sci"].casefold()] = item
    return taxa


def _labels(scientific, english, names=None, taxon_id=""):
    path = _library() / "data" / "taxonomy.csv"
    names = names if isinstance(names, dict) else {}
    try:
        taxa = _taxonomy(path, path.stat().st_mtime_ns) if path.is_file() else {}
        item = taxa.get(scientific.casefold() if scientific else taxon_id)
        if item:
            scientific, english, dutch, translations = item
            if not names and translations and translations != "NULL":
                names = json.loads(translations)
            names = {**(names or {}), "nl": dutch}
    except BROKEN:
        # Local translations are optional. A damaged catalogue must not
        # prevent looking up the submitted binomial on public services.
        names = {}
    others = [names.get(k) for k in ("nl", "de", "fr", "es", "it", "pt")]
    return {
        "scientific": scientific,
        "species": english or scientific,
        "species_nl": names.get("nl", ""),
        "names_line": " · ".join(dict.fromkeys(_plain(n) for n in others if n and n != "NULL")),
    }


def _period(prompt, today):
    match = re.search(r"\bweek(?:nummer|number)?\s*[:#-]?\s*(\d{1,2})\b", prompt, re.IGNORECASE)
    if match:
        year = re.search(r"\b(20\d\d)\b", prompt)
        week = int(match[1])
        try:
            first = date.fromisocalendar(
                int(year[1]) if year else today.isocalendar().year, week, 1
            )
        except ValueError as exc:
            raise ValueError("Kies een geldig ISO-weeknummer en jaartal voor de weekfoto.") from exc
        return first, min(today, first + timedelta(days=6)), week
    monday = today - timedelta(days=today.weekday())
    if re.search(r"\b(vorige|last|previous) week\b", prompt, re.IGNORECASE):
        start = monday - timedelta(days=7)
        return start, monday - timedelta(days=1), start.isocalendar().week
    if re.search(r"\b(deze|this) week\b", prompt, re.IGNORECASE):
        return monday, today, monday.isocalendar().week
    return today - timedelta(days=6), today, None


def _endpoint(root):
    value = os.getenv("TOP_OBSERVATIONS_URL")
    settings = root / ".env"
    if not value and settings.is_file():
        with settings.open(encoding="utf-8-sig") as stream:
            for line in stream:
                if match := re.match(r"^\s*(?:export\s+)?TOP_OBSERVATIONS_URL\s*=\s*(.+)", line):
                    value = match[1].strip().strip("\"'")
                    break
    return value if value and _valid(value, {API_HOST}) else None


def _observations(log, week):
    # The configured endpoint can contain a private query string. Neither the
    # request nor an exception string may enter the timeline or generated files.
    root = _library()
    try:
        url = _endpoint(root)
        if url:
            params = {"weeknumber": week} if week else None
            feed = json.loads(_get(url, {API_HOST}, params, limit=5_000_000))
            for row in feed["data"]:
                if isinstance(row, dict):
                    yield row, None
    except BROKEN:
        log.event(
            "source_error", message="FaunaMap-feed niet beschikbaar. Lokaal archief controleren."
        )
    files = (root / "posts").glob(
        "*photo-of-the-week*/runs/*/workspace/top-observations/candidates.json"
    )
    for path in sorted(files, reverse=True):
        try:
            if not path.resolve().is_relative_to((root / "posts").resolve()):
                continue
            for row in load(path)["candidates"]:
                if isinstance(row, dict):
                    yield row, path.parent / "images"
        except BROKEN:
            continue


def _weekly(log, prompt):
    start, end, week = _period(prompt, date.today())
    log.event("photo_search", provider="FaunaMap", start=start.isoformat(), end=end.isoformat())
    for row, folder in _observations(log, week):
        try:
            uid = str(row["id"])
            if not re.fullmatch("[0-9a-f]{32}", uid):
                continue
            observed = date.fromisoformat(str(row.get("observed_at") or row.get("observed"))[:10])
            if not start <= observed <= end:
                continue
            author = _plain(row.get("image_author_name") or row.get("photographer"))
            url = str(row.get("image_url") or row.get("url") or "")
            if not author or not _valid(url, CDNS) or row.get("problems"):
                continue
            # Only the public CDN path goes to the contact sheet or credits.
            url = urlsplit(url)._replace(query="").geturl()
            labels = _labels(
                _plain(row.get("scientific")),
                _plain(row.get("taxon_name") or row.get("species")),
                row.get("names"),
                str(row.get("taxonomy_id", "")),
            )
            if not labels["species"]:
                continue
            place = _plain(row.get("place_name") or row.get("place"))
            if re.search(r"\d|@|://", place):
                place = ""
            info = {
                **labels,
                "observed": observed.isoformat(),
                "week": observed.isocalendar().week,
                "country": _plain(row.get("country_code") or row.get("country")),
                "place": place,
                "photographer": author,
            }
            photo = {
                "title": labels["species"],
                "author": author,
                "page": url,
                "url": url,
                "license": "FaunaMap · community",
                "license_url": "",
                "fauna": info,
            }
            if folder:
                ext = Path(urlsplit(url).path).suffix.lower()
                if ext not in (".webp", ".jpg", ".jpeg", ".png"):
                    continue
                if (folder / (uid + ext)).is_file():
                    photo["_local"] = (folder, uid + ext)
                if isinstance(row.get("box"), dict):
                    photo["_box"] = row["box"].get("box")
            yield photo
        except BROKEN:
            continue


def _week_pools(log, prompt):
    """Prefer a named subject, and use cached bytes for duplicate feed entries."""
    photos = {}
    for photo in _weekly(log, prompt):
        key = photo["url"]
        if key not in photos or "_local" in photo:
            photos[key] = photo

    text = " " + _key(prompt) + " "
    named, others = [], []
    for photo in photos.values():
        names = (
            _key(photo["fauna"].get(k))
            for k in ("scientific", "species", "species_nl", "photographer", "place")
        )
        if any(len(name) >= 4 and f" {name} " in text for name in names):
            named.append(photo)
        else:
            others.append(photo)
    # A second batch is useful when the first images are duplicates or
    # unavailable. Keep requests bounded even if the feed is very large.
    for group in (named, others):
        for i in range(0, min(len(group), 16), 8):
            yield group[i : i + 8]


def _rights(code):
    if code in {"CC0-1.0", "cc0"}:
        return "CC0", "https://creativecommons.org/publicdomain/zero/1.0/"
    if code in {"PD", "PD-USGov"}:
        return code, "https://commons.wikimedia.org/wiki/Commons:Public_domain"
    if code == "cc-by":
        code = "CC-BY-4.0"
    if re.fullmatch(r"CC-BY-[1234]\.0", code):
        return f"CC BY {code[-3:]}", f"https://creativecommons.org/licenses/by/{code[-3:]}/"
    raise ValueError("Geen ondersteunde licentie.")


def _catalog():
    path = _library() / "media" / "catalog.csv"
    if path.is_file():
        with path.open(encoding="utf-8-sig", newline="") as source:
            yield from csv.DictReader(source, delimiter=";")


def _local(kind, names, country, place):
    for row in _catalog():
        if row.get("type") != kind or "pending" in (row.get("description") or "").lower():
            continue
        if names.get("scientific"):
            if _key(row["subject.scientific"]) != _key(names["scientific"]):
                continue
        elif not (
            country
            and row["subject.name"]
            and _key(row["subject.country"]) == _key(country)
            and (
                not place
                or _key(place) in _key(row["subject.name"])
                or _key(row["subject.name"]) in _key(place)
            )
        ):
            continue
        try:
            license_name, url = _rights(row["license"])
        except ValueError:
            continue
        if not row["creator"] or not row["source_url"].startswith("https://"):
            continue
        yield {
            "title": row["subject.en"] or row["subject.name"],
            "author": row["creator"],
            "page": row["source_url"],
            "url": row["source_url"],
            "license": license_name,
            "license_url": url,
            "_local": (_library() / "media", row["path"]),
            "attribution": row["attribution_text"],
            "_place": row["subject.name"],
            "_tags": row["tags"],
            "_note": row["description"],
        }


def _naturalist(names, kind):
    scientific = names["scientific"]
    params = {
        "taxon_name": scientific,
        "quality_grade": "research",
        "locale": "en",
        "captive": "false",
        kind + "s": "true",
        kind + "_license": "cc0,cc-by",
        "per_page": 25,
        "order_by": "votes",
    }
    api = "https://api.inaturalist.org/v1/observations"
    data = json.loads(_get(api, {"api.inaturalist.org"}, params, limit=5_000_000))
    for obs in data["results"]:
        taxon = obs.get("taxon") or {}
        if _key(taxon.get("name")) != _key(scientific) or obs.get("quality_grade") != "research":
            continue
        for item in obs.get(kind + "s") or []:
            code = item.get("license_code")
            if code not in {"cc-by", "cc0"}:
                continue
            license_name, license_url = _rights(code)
            author = _plain(item.get("attribution"))
            url = item.get("file_url" if kind == "sound" else "url")
            if not author or not url or not _valid(url, INAT):
                continue
            if kind == "photo":
                size = item.get("original_dimensions") or {}
                if min(size.get("width", 0), size.get("height", 0)) < 680:
                    continue
                url = url.replace("/square.", "/original.")
            yield {
                "title": names["species"],
                "author": author,
                "page": f"https://www.inaturalist.org/observations/{int(obs['id'])}",
                "url": url,
                "license": license_name,
                "license_url": license_url,
            }
            break


def _remote(shot, names):
    # Never substitute a generic keyword match for a named species.
    scientific = names.get("scientific")
    query = scientific or shot.get("place") or shot["query"]
    geographic = set(_key(query).split()) - {
        "national",
        "park",
        "nature",
        "reserve",
        "landscape",
        "the",
        "and",
        "of",
        "region",
        "valley",
        "lake",
        "forest",
        "island",
        "river",
        "mount",
        "sea",
        "bay",
    }
    for provider in (media.commons, media.openverse, media.wordpress):
        try:
            for item in provider(query):
                title = _key(item["title"])
                if not media.allowed(item["url"]) or not item["author"] or not item["page"]:
                    continue
                if scientific:
                    if " " + _key(scientific) + " " not in " " + title + " ":
                        continue
                elif not geographic or not geographic.issubset(title.split()):
                    continue
                yield item
        except BROKEN:
            continue


def _bytes(photo):
    if "_local" in photo:
        return _file(*photo["_local"])
    return _get(photo["url"], media.HOSTS | INAT | CDNS)


def _assess(data, photo, project):
    with Image.open(BytesIO(data), formats=("JPEG", "PNG", "WEBP")) as img:
        w, h = img.size
        suffix = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}[img.format]
        if w * h > 55_000_000 or min(w, h) < 460 or max(w, h) < 720:
            raise ValueError("Te weinig detail.")
        img.thumbnail((360, 360))
        gray = ImageOps.exif_transpose(img).convert("L")
    mean = ImageStat.Stat(gray).mean[0]
    if not 20 < mean < 240 or ImageStat.Stat(gray).stddev[0] < 12:
        raise ValueError("Geen bruikbaar contrast.")
    sharp = ImageStat.Stat(
        gray.filter(ImageFilter.FIND_EDGES).crop((1, 1, gray.width - 1, gray.height - 1))
    ).stddev[0]
    if sharp < 4:
        raise ValueError("Te weinig scherpe randen.")
    ratio = project.get("width", 1080) / project.get("height", 1920)
    score = (
        min(1.4, w / ratio / 1700, h / 1700)
        + min(1.2, sharp / 35)
        + min(ratio * h / w, w / h / ratio)
    )
    tags = photo.get("_tags", "").split(",")
    score += (
        0.5 * ("clean-background" in tags)
        + 0.4 * ("subject-medium" in tags)
        - 0.8 * ("subject-small" in tags)
    )
    if box := photo.get("_box"):
        x, y, x2, y2 = box
        photo["fauna"].update(focus_x=round((x + x2) * 50), focus_y=round((y + y2) * 50))
        if (x2 - x) * (y2 - y) < 0.04:
            score -= 0.65
    tiny = list(gray.resize((9, 8)).tobytes())
    signature = sum((p > q) << i for i, (p, q) in enumerate(pairwise(tiny)) if i % 9 != 8)
    return score, signature, w, h, suffix


def _read_option(photo):
    try:
        return photo, _bytes(photo)
    except BROKEN:
        return photo, None


def _options(log, project, number, pools, names):
    accepted = []
    seen = set()
    for pool in pools:
        try:
            batch = islice((p for p in pool if p["url"] not in seen), 8)
            with ThreadPoolExecutor(max_workers=3) as readers:
                for photo, data in readers.map(_read_option, batch):
                    if not data:
                        continue
                    try:
                        score, signature, w, h, suffix = _assess(data, photo, project)
                        if any((signature ^ old[1]).bit_count() < 6 for old in accepted):
                            continue
                        seen.add(photo["url"])
                        photo.update(width=w, height=h)
                        if names:
                            photo["fauna"] = {
                                **names,
                                "place": photo.get("_place") or names.get("place", ""),
                                "photographer": photo["author"],
                            }
                        accepted.append((score, signature, photo, data, suffix))
                        accepted.sort(key=lambda row: -row[0])
                        del accepted[4:]
                    except BROKEN:
                        continue
        except BROKEN:
            log.event("source_error", message="Een fotobron is tijdelijk niet beschikbaar.")
        if len(accepted) >= 2 or (accepted and accepted[0][0] >= 2.8):
            break
    result = []
    for i, (_, _, photo, data, suffix) in enumerate(accepted, 1):
        name = f"{number:02}-{i}.{suffix}"
        (log.root / "assets" / name).write_bytes(data)
        result.append({k: v for k, v in photo.items() if not k.startswith("_")} | {"file": name})
    return result


def _passage(raw, note, target):
    """Keep the original call. Start just before a marker or a sustained active interval."""
    header = raw[:12]
    if not (
        header.startswith((b"RIFF", b"fLaC", b"OggS", b"ID3", b"\xff")) or header[4:8] == b"ftyp"
    ):
        raise ValueError("Onbekend audioformaat.")
    rate = 24000
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        source = Path(tmp) / "call"
        source.write_bytes(raw)
        decoded = subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-nostdin",
                "-protocol_whitelist",
                "file",
                "-i",
                str(source),
                "-t",
                "90",
                "-vn",
                "-ac",
                "1",
                "-ar",
                str(rate),
                "-f",
                "s16le",
                "pipe:1",
            ],
            capture_output=True,
            check=True,
            timeout=16,
        )
        pcm = np.frombuffer(decoded.stdout, dtype="<i2")
        if pcm.size < rate or np.max(np.abs(pcm.astype(float))) < 48:
            raise ValueError("Geen hoorbare opname.")
        marker = re.search(r"\b(\d{1,2}):(\d\d)\b", note)
        seconds = int(marker[1]) * 60 + int(marker[2]) if marker else None
        if seconds is None or seconds * rate >= pcm.size:
            # Energy above the low rumble of wind, averaged over ~1 second
            # to avoid choosing a single click at the microphone.
            block = rate // 10
            frames = pcm[: pcm.size // block * block].astype(float).reshape(-1, block)
            energy = np.std(np.diff(frames, axis=1), axis=1)
            seconds = np.argmax(np.convolve(energy, np.ones(10), mode="valid")) / 10
        start = max(0, min(int((seconds - 0.45) * rate), pcm.size - rate))
        temp = Path(tmp) / "out.wav"
        with wave.open(str(temp), "wb") as stream:
            stream.setparams((1, 2, rate, 0, "NONE", "not compressed"))
            stream.writeframes(pcm[start : start + rate * 16].tobytes())
        temp.replace(target)


def _recording(log, names):
    try:
        local = sorted(_local("audio", names, "", ""), key=lambda r: "other-species" in r["_tags"])
    except BROKEN:
        local = []
    for pool in (local, _naturalist(names, "sound")):
        try:
            for i, audio in enumerate(pool):
                if i >= 6:
                    break
                try:
                    _passage(_bytes(audio), audio.get("_note", ""), log.root / "bird-call.wav")
                    return f"Bird call · {names['scientific']} — {audio['author']} · {audio['page']} · {audio['license']} {audio['license_url']}"
                except (*BROKEN, subprocess.SubprocessError):
                    continue
        except BROKEN:
            continue
    log.event("source_error", message="Geen geverifieerde vrije opname gevonden voor deze vogel.")
    return ""


def _landscape(log, project, shot, country, slot, *, habitat=False):
    place = shot.get("place", "")
    labels = {"country": country, "place": place, "habitat": habitat}
    pools = [_local("image", labels, country, place), _remote(shot, labels)]
    return _options(log, project, slot, pools, labels)


def _bird(log, project, shot, country, slot):
    sci = _plain(shot.get("scientific"))
    if len(sci.split()) < 2:
        raise ValueError("Geef de wetenschappelijke soortnaam van deze vogel op.")
    names = {
        **_labels(sci, shot.get("species_en", "")),
        "country": country,
        "place": shot.get("place", ""),
    }
    pools = [
        _local("image", names, country, names["place"]),
        _naturalist(names, "photo"),
        _remote(shot, names),
    ]
    choices = _options(log, project, slot, pools, names)
    if not choices and country and names["place"]:
        # A photograph of the stated habitat can illustrate a field note,
        # never a quiz answer or a claim that the animal is in the image.
        choices = _landscape(log, project, shot, country, slot, habitat=True)
    if not choices:
        raise ValueError(
            f"Geen scherpe foto met controleerbare soort voor {sci}. Controleer de soortnaam en probeer opnieuw."
        )
    return choices


def collect_fauna(log, project, board):
    kind = project["blueprint"]["format"]
    scenes = board["scenes"]
    if len(scenes) != {PHOTO: 3, QUIZ: 4, COUNTRY: 5}[kind]:
        raise ValueError("Het aantal scènes past niet bij het gekozen FaunaMap-posttype.")
    rows = {}
    country = board.get("country", "") if kind == COUNTRY else ""
    for shot in scenes:
        shot["source"] = "web"
    for i in [2, 3, 4, 1] if kind == COUNTRY else [1]:
        shot = scenes[i - 1]
        path = log.root / "assets" / f"{i:02}-choices.json"
        choices = load(path) if path.is_file() else []
        if choices and all((path.parent / p["file"]).is_file() for p in choices):
            rows[i] = choices
            continue
        with log.track(f"FaunaMap · foto’s voor scène {i:02}"):
            if kind == PHOTO:
                choices = _options(log, project, i, _week_pools(log, project["prompt"]), {})
                if not choices:
                    raise ValueError(
                        "Geen geschikte FaunaMap-communityfoto in de gevraagde periode. Kies een andere ISO-week of controleer de feed."
                    )
            elif kind == COUNTRY and i == 1:
                choices = _landscape(log, project, shot, country, i)
                if not choices:
                    choices = _landscape(
                        log, project, {"query": country + " landscape"}, country, i
                    )
                if not choices:
                    choices = [rows[j][0] for j in (2, 3, 4)]
            else:
                choices = _bird(log, project, shot, country, i)
            log.event("photo_results", count=len(choices), candidates=choices)
        if kind == QUIZ:
            with log.track("Echte vogelroep"):
                credit = _recording(log, choices[0]["fauna"])
                if credit:
                    for photo in choices:
                        photo["audio_credit"] = credit
        save(path, choices)
        rows[i] = choices
    if kind == COUNTRY:
        # Opening options may show a different site in the same country.
        if not all(p["fauna"].get("place") == scenes[0].get("place") for p in rows[1]):
            for shot in (scenes[0], scenes[-1]):
                shot.update(subject=country, place="")
        for i in (2, 3, 4):
            info = rows[i][0]["fauna"]
            if info.get("species"):
                scenes[i - 1].update(species_en=info["species"], subject=info["species"])
    return [rows.get(i, rows[1]) for i in range(1, len(scenes) + 1)]
