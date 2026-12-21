"""Editable post drafts and reusable assets. Each render becomes a separate version."""

from __future__ import annotations

import base64
import hashlib
import re
import shutil
import subprocess
import zipfile
from functools import lru_cache
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps

from instarocket.diagnostics.log import Journal
from instarocket.generation import music
from instarocket.generation.media import export, graphic_edit
from instarocket.rendering.layers import STYLE_KEYS
from instarocket.rendering.render import render
from instarocket.rendering.video import FPS, validate_dimensions
from instarocket.storage import digest, load, save, stamp

from .blueprint import OPTIONS, music_settings, text

BASE_FILES = (
    "project.json",
    "storyboard.json",
    "edit.json",
    "montage.json",
    "sources.json",
    "reel.mp4",
    "debug/ffprobe.json",
)


def inside(path, parent):
    real = path.resolve()
    if not real.is_relative_to(parent.resolve()):
        raise ValueError("Ongeldig pad")
    return real


def complete_version(log, draft, **details):
    """Make a version visible only after its video and publication package are complete."""
    folder = log.root
    with zipfile.ZipFile(folder / "publicatie.zip", "w") as archive:
        for file in ("reel.mp4", "cover.jpg", "post.txt", "credits.txt"):
            if (folder / file).is_file():
                archive.write(folder / file, file)
    log.event("finished", success=True)
    total = log.flush()["total_tokens"]
    save(folder / "ready.json", {
        "digest": digest(draft), "tokens": total, "voice": draft.get("voice", ""), **details,
    })
    return {"version": folder.name, "tokens": total}


def asset(folder, name):
    if Path(name).name != name or Path(name).suffix.lower() not in {
        ".jpg",
        ".jpeg",
        ".png",
        ".webp",
    }:
        raise ValueError("Ongeldige bestandsnaam voor een afbeelding")
    return inside(folder / name, folder)


def contact_image(path, *, small=False):
    return thumbnail(str(path), path.stat().st_mtime_ns, small)


@lru_cache(maxsize=180)
def thumbnail(filename, mtime, small=False):
    out = BytesIO()
    with Image.open(filename) as im:
        im.draft("RGB", (680, 950))
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((320, 340) if small else (1100, 950), Image.Resampling.LANCZOS)
        im.save(out, format="JPEG", quality=82, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode("ascii")


@lru_cache(maxsize=8)
def soundtrack(filename, mtime):
    """The preview plays the existing soundtrack. No generation when navigating."""
    data = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-nostdin",
            "-i",
            filename,
            "-vn",
            "-ac",
            "1",
            "-ar",
            "32000",
            "-b:a",
            "80k",
            "-f",
            "mp3",
            "-",
        ],
        capture_output=True,
        timeout=20,
        check=False,
    )
    if data.returncode:
        return ""
    return "data:audio/mpeg;base64," + base64.b64encode(data.stdout).decode("ascii")


def validate(draft, library, shots):
    from instarocket.voice.synthesis import check_voice

    check_voice(draft.get("voice", ""))
    rows = draft["scenes"]
    music_settings(draft)
    validate_dimensions(draft["width"], draft["height"])
    text(draft.get("finishing", ""), "AI-regie")
    if not rows:
        raise ValueError("Kies ten minste één scène.")
    seen = set()
    for row in rows:
        uid = row["uid"]
        if type(uid) is not int or uid < 1 or uid in seen:
            raise ValueError("Onbekende of dubbele scène.")
        seen.add(uid)
        text(row.get("visual", ""), "Beeldregie")
        for ref in row.get("references", []):
            if ref.get("kind") not in {"audio", "video"} or not any(
                ref.get(key, "").startswith(("https://", "http://")) for key in ("url", "page")
            ):
                raise ValueError("Ongeldige mediabron.")
        if row["file"] is not None and (not isinstance(row["file"], str) or row["file"] not in library):
            raise ValueError("De gekozen foto ontbreekt.")
        if any(not isinstance(row.get(field, ""), str) for field in ("title", "line", "narration")):
            raise ValueError("Ongeldige scènetekst.")
        for key, choices in OPTIONS.items():
            if key != "source" and key in row and row[key] not in choices:
                raise ValueError(f"Ongeldige scène-instelling ({key}).")
        text(row.get("kicker", ""), "Boventitel")
        palette = row.get("palette", [])
        if not isinstance(palette, list) or any(
            not isinstance(c, str) or not re.fullmatch(r"#[a-fA-F0-9]{6}", c) for c in palette
        ):
            raise ValueError("Ongeldig kleurenpalet.")
        if any(type(row[k]) is not int or not 0 <= row[k] <= 100 for k in ("focus_x", "focus_y")):
            raise ValueError("Ongeldige uitsnede.")
        if type(row["frames"]) is not int or row["frames"] < 1:
            raise ValueError("Elke scène heeft minstens één frame nodig.")
    if any(not isinstance(draft[k], str) for k in ("caption", "hashtags")):
        raise ValueError("Ongeldige publicatietekst.")


class Studio:
    def __init__(self, owner, name):
        self.name = name
        self.original = owner.post_path(name)
        if not all((self.original / filename).is_file() for filename in BASE_FILES):
            raise ValueError("Open een afgeronde productie.")
        self.base = self.original
        self.project = load(self.original / "project.json")
        self.board = load(self.original / "storyboard.json")
        self.duration = self.project["duration"]
        self.path = self.base / "draft.json"
        self.catalog = self.base / "library.json"

    def defaults(self):
        montage = load(self.original / "montage.json")
        edit = load(self.original / "edit.json")
        cuts = [m["frame"] for m in montage] + [round(self.duration * FPS)]
        return {
            "caption": edit["caption"],
            **music_settings(self.project),
            "width": self.project["width"], "height": self.project["height"],
            "finishing": self.project.get("finishing", ""),
            "voice": self.project.get("voice", ""),
            "hashtags": " ".join(edit["hashtags"]),
            "scenes": [
                {
                    "uid": i + 1,
                    "file": m["file"],
                    "source": m["source"],
                    "visual": m.get("visual", ""),
                    "title": m["title"],
                    "line": m["line"],
                    "focus_x": int(row["focus_x"]),
                    "focus_y": int(row["focus_y"]),
                    "motion": m.get("motion", row.get("motion", "auto")),
                    **{k: row[k] for k in STYLE_KEYS if k in row},
                    "narration": row.get("narration", ""),
                    "frames": cuts[i + 1] - cuts[i],
                }
                for i, (m, row) in enumerate(zip(montage, edit["scenes"], strict=True))
            ],
        }

    def draft(self):
        if not self.path.is_file():
            return self.defaults()
        value = load(self.path)
        return value | music_settings(value)

    def draft_for(self, version):
        """Return a detached copy. Inspecting an earlier render never restores it."""
        if version == "draft":
            return self.draft()
        if version == "original":
            return self.defaults()
        return load(self.version(version) / "draft.json")

    def extras(self):
        return load(self.catalog) if self.catalog.exists() else {}

    def library(self):
        photos = {}
        folder = self.original / "assets"
        for meta in sorted(folder.glob("*-choices.json")):
            for p in load(meta):
                photos[p["file"]] = {**p, "kind": "web", "uid": int(meta.name.split("-")[0])}
        for i, (s, p) in enumerate(
            zip(
                load(self.original / "montage.json"),
                load(self.original / "sources.json"),
                strict=True,
            ),
            1,
        ):
            if s["file"] is not None:
                photos[s["file"]] = {**p, "kind": s["source"], "uid": i}
        photos.update(self.extras())
        return photos

    def source(self, name, info):
        path = asset(self.original / "assets", name)
        if not path.is_file():
            raise ValueError(f"{name} ontbreekt. Kies een andere foto of herstel het bestand.")
        return path

    def store(self, draft, revision):
        validate(draft, self.library(), self.board["scenes"])
        previous = self.draft()
        if previous != draft:
            if digest(previous) != revision:
                raise ValueError(
                    "Het concept is in een ander venster gewijzigd. Herlaad de pagina."
                )
            save(self.path, draft)
        return digest(draft)

    def upload(self, uid, data):
        raw = base64.b64decode(data, validate=True)
        with Image.open(BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as img:
            img.load()
            fmt = img.format
        return self.add(uid, raw, {"kind": "upload", "title": "Eigen foto"}, "." + fmt.lower())

    def add(self, uid, raw, info, suffix):
        if type(uid) is not int or uid < 1:
            raise ValueError("Ongeldige scène.")
        name = hashlib.sha256(raw).hexdigest()[:20] + suffix
        extra = self.extras()
        target = asset(self.base / "assets", name)
        target.parent.mkdir(exist_ok=True)
        if name not in extra or not target.exists():
            target.write_bytes(raw)
            extra[name] = {**info, "file": name, "added": True, "uid": uid}
            save(self.catalog, extra)
        return name

    def versions(self):
        root = self.base / "renders"
        return sorted(
            [p.name for p in root.glob("*") if (p / "ready.json").is_file()], reverse=True
        )

    def version(self, version):
        if version == "original":
            return self.original
        if version not in self.versions():
            raise ValueError("Deze versie is niet beschikbaar.")
        return inside(self.base / "renders" / version, self.base)

    def final_version(self):
        path = self.base / "final.json"
        if not path.is_file():
            return ""
        key = load(path)["version"]
        if (
            key
            and (key == "original" or key in self.versions())
            and (self.version(key) / "reel.mp4").is_file()
        ):
            return key
        return ""

    def set_final(self, version):
        """Change only the pointer. Neither the source nor a previous MP4 is modified."""
        if version != "" and not (self.version(version) / "reel.mp4").is_file():
            raise ValueError("Deze versie heeft geen video.")
        save(self.base / "final.json", {"version": version})
        return {"final": version}

    def render_copy(self, draft, progress, *, base_version="draft", prompt=""):
        library = self.library()
        validate(draft, library, self.board["scenes"])
        original = self.defaults()
        if draft == original:
            return {"version": "original", "cached": True, "tokens": 0}
        # Publication-only edits reuse the already verified file, including bespoke work.
        footage = {k: v for k, v in draft.items() if k not in ("caption", "hashtags")}
        reuse = self.original if all(original.get(k) == v for k, v in footage.items()) else None
        for previous in self.versions():
            version = self.version(previous)
            if (
                load(version / "ready.json")["digest"] == digest(draft)
                and (version / "reel.mp4").is_file()
                and (version / "post.txt").is_file()
                and (version / "publicatie.zip").is_file()
            ):
                return {"version": previous, "cached": True, "tokens": 0}
            if reuse is None and (version / "reel.mp4").is_file():
                saved = load(version / "draft.json")
                if all(saved.get(k) == v for k, v in footage.items()):
                    reuse = version
        version = stamp()
        folder = self.base / "renders" / version
        (folder / "assets").mkdir(parents=True)
        project = self.project | music_settings(draft) | {
            "voice": draft.get("voice", self.project.get("voice", "")),
            "width": draft["width"], "height": draft["height"],
            "duration": sum(s["frames"] for s in draft["scenes"]) / FPS,
            "finishing": draft.get("finishing", ""),
            "finishing_source": base_version if base_version != "draft" else "original",
        }
        save(folder / "draft.json", draft)
        log = Journal(folder, self.project["model"])
        log.event("run", project=project, action="local_render")
        try:
            if reuse:
                project = load(reuse / "project.json")
            else:
                if project["background_music"]:
                    progress("Achtergrondmuziek voorbereiden")
                music.prepare(log, self.original, project, draft)
            save(folder / "project.json", project)
            progress("Beeld en tekst voorbereiden")
            scenes, choices, edits = [], [], []
            with log.track("Lokale selectie en credits"):
                for i, s in enumerate(draft["scenes"], 1):
                    uid = s["uid"]
                    originals = self.board["scenes"]
                    shot = dict(originals[uid - 1]) if uid <= len(originals) else {}
                    shot.update(id=i, uid=uid, source="custom" if s.get("source") == "custom" else "graphic",
                                visual=s.get("visual", shot.get("visual", "")))
                    shot["references"] = s.get("references", [])
                    for key in STYLE_KEYS:
                        if key in s:
                            shot[key] = s[key]
                    if s["file"] is None:
                        choices.append([])
                        edit = graphic_edit()
                    else:
                        meta = library[s["file"]]
                        path = self.source(s["file"], meta)
                        shutil.copyfile(path, folder / "assets" / path.name)
                        if s.get("source") != "custom":
                            shot["source"] = meta["kind"]
                        choices.append([meta])
                        edit = {"choice": 1, "focus_x": s["focus_x"], "focus_y": s["focus_y"]}
                    scenes.append(shot)
                    for field in ("title", "line", "motion", "frames", "text_position"):
                        if field in s:
                            edit[field] = s[field]
                    edit["narration"] = s.get("narration", "") if project["voice"] else ""
                    edits.append(edit)
                selection = {
                    "scenes": edits,
                    "caption": draft["caption"],
                    "hashtags": draft["hashtags"].split(),
                }
                final = export(folder, {"scenes": scenes}, choices, selection, music_source=project.get("music_source"))
                save(folder / "selection.json", final)
            if reuse:
                progress("Bestaande montage hergebruiken")
                for name in ("reel.mp4", "cover.jpg", "montage.json", "credits.txt"):
                    shutil.copyfile(reuse / name, folder / name)
                if (reuse / "finishing").is_dir():
                    shutil.copytree(reuse / "finishing", folder / "finishing")
                credits = (folder / "credits.txt").read_text(encoding="utf-8").strip()
                (folder / "post.txt").write_text(
                    "\n\n".join(filter(None, (draft["caption"], draft["hashtags"], credits))) + "\n",
                    encoding="utf-8",
                )
            else:
                progress("MP4 renderen met FFmpeg")
                render(log, project, final, post_root=self.original)
            progress("Publicatiepakket maken")
            return complete_version(log, draft, prompt=prompt, base_version=base_version)
        except Exception as exc:
            log.event("finished", success=False, message=str(exc))
            raise

    def material(self, action, uid, prompt, progress, *, again=False, kind="photo"):
        """Create or reuse material for a single scene."""
        from instarocket.generation import codex
        from instarocket.generation.media_search import KINDS, discover, photos

        prompt = prompt.strip()
        if type(uid) is not int or uid < 1 or not prompt:
            raise ValueError("Kies een scène en geef een opdracht.")
        key = digest([action, uid, prompt, self.project["model"], kind])
        links = self.base / "searches" / f"{key}.json"
        if action == "search" and not again and links.is_file():
            return {**load(links), "tokens": 0, "cached": True}
        extras = self.extras()
        if action in ("image", "search") and not again:
            cached = [
                f
                for f, v in extras.items()
                if v.get("request") == key and (self.base / "assets" / f).is_file()
            ]
            if cached:
                return {"files": cached, "tokens": 0, "cached": True, "uid": uid, "action": action}
        work = self.base / "tasks" / stamp()
        (work / "assets").mkdir(parents=True)
        log = Journal(work, self.project["model"])
        save(work / "project.json", self.project)
        result = {"uid": uid, "action": action}
        try:
            if action == "image":
                progress(f"Codex maakt een beeld voor scène {uid:02}")
                with log.track(f"AI-beeld · scène {uid:02}", ai=True, scenes=[uid], status="Beeld maken"):
                    path = work / "assets" / "image.png"
                    codex.image(log, prompt, path)
                    with Image.open(path) as img:
                        img.verify()
                    result["files"] = [
                        self.add(
                            uid,
                            path.read_bytes(),
                            {"kind": "ai", "title": prompt, "request": key},
                            ".png",
                        )
                    ]
            elif action == "search":
                progress("Media zoeken op internet")
                shot = {"id": uid, "query": prompt}
                initial = None
                if kind != "photo":
                    initial = discover(log, [dict(shot, kind=kind)])
                    if kind == "auto":
                        kind = initial[0].get("kind")
                        if kind not in KINDS:
                            raise ValueError("Geen mediatype herkend. Kies een mediatype en probeer opnieuw.")
                if kind == "photo":
                    found = photos.search(log, [shot], initial=initial)[uid]
                    if not found:
                        raise ValueError("Geen webfoto opgehaald. Bekijk de bronmeldingen in het logboek.")
                    result["files"] = [
                        self.add(uid, asset(work / "assets", p["file"]).read_bytes(),
                                 {**p, "kind": "web", "request": key}, ".jpg")
                        for p in found
                    ]
                else:
                    sources = [p for p in initial[0].get("candidates", [])
                               if any(p.get(k, "").startswith(("https://", "http://")) for k in ("page", "url"))]
                    if not sources:
                        raise ValueError("Geen bruikbare bron gevonden. Bekijk het logboek.")
                    result.update(media_kind=kind, sources=sources)
                    links.parent.mkdir(exist_ok=True)
                    save(links, result)
            elif action == "text":
                progress(f"Codex schrijft tekst voor scène {uid:02}")
                with log.track(f"Scènetekst {uid:02}", ai=True, scenes=[uid], status="Tekst schrijven"):
                    text = codex.ask(
                        log,
                        "Rewrite the on-screen text for one video scene in the requested language "
                        "or keep the original language. Return JSON only. "
                        "Follow the user’s instructions.\n" + prompt,
                        codex.obj(title=codex.TEXT, line=codex.TEXT),
                    )
                    result["copy"] = text
            else:
                raise ValueError("Onbekende taak.")
            log.event("finished", success=True)
            result["tokens"] = log.flush()["total_tokens"]
            return result
        except Exception as exc:
            log.event("finished", success=False, message=str(exc))
            log.flush()
            raise
