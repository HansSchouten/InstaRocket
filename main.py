"""InstaRocket command line."""

import argparse
import os
import shutil
import sys
import traceback
from pathlib import Path
from uuid import UUID

from instarocket.diagnostics.log import PRICING, Journal
from instarocket.generation.plan import edit, generate, storyboard
from instarocket.projects import projects
from instarocket.rendering.video import H, W
from instarocket.storage import load, save, stamp


def _project(selector):
    available = projects()
    if not available:
        raise ValueError("Maak eerst een project aan of gebruik --output voor losse uitvoer.")
    if selector is None:
        return next(iter(available.values()))
    key = selector.strip().casefold()
    if key in available:
        return available[key]
    try:
        uid = UUID(key)
    except ValueError:
        pass
    else:
        for value in (uid.hex, str(uid)):
            if value in available:
                return available[value]
    matches = [p for p in available.values() if p.name.casefold() == key]
    if not matches:
        raise ValueError(f"Geen project met naam of ID {selector!r}.")
    if len(matches) > 1:
        raise ValueError("Meerdere projecten met dezelfde naam. Gebruik het project-ID.")
    return matches[0]


def _post_owner(root):
    """Only update Studio for direct children of a registered project's posts folder."""
    if root.parent.name != "posts" or os.getenv("INSTAROCKET_WORKER"):
        return None
    for owner in projects().values():
        if root.parent == owner.root / "posts":
            try:
                return owner if root == owner.post_path(root.name) else None
            except ValueError:
                return None
    return None


def main():
    parser = argparse.ArgumentParser(description="Maak een video met lokale Codex en FFmpeg.")
    parser.add_argument("prompt", nargs="?", help="Wat moet de video laten zien?")
    parser.add_argument("--duration", type=int, default=30, help="Duur in hele seconden")
    parser.add_argument("--mode", choices=["hybrid", "web", "ai"], default="hybrid")
    parser.add_argument(
        "--model", default="gpt-6.3-astra", choices=list(load(PRICING)["per_million"])
    )
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--project", help="Projectnaam of UUID, standaard het eerste project")
    target.add_argument("--output", type=Path, help="Nieuwe, losse uitvoermap buiten Studio")
    target.add_argument(
        "--resume", type=Path, help="Hervat een bestaande productie of monteer die opnieuw"
    )
    parser.add_argument("--music", type=Path, help="Eigen geluidsbestand voor een nieuwe productie")
    parser.add_argument(
        "--max-extra-ai",
        type=int,
        choices=range(17),
        metavar="N",
        help="Maximaal aantal vervangende AI-foto's in hybrid (standaard 2)",
    )
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        parser.error("FFmpeg en FFprobe moeten in PATH staan.")
    if args.resume:
        if args.prompt or args.music or not (args.resume / "project.json").is_file():
            parser.error(
                "Gebruik --resume met een bestaande projectmap zonder nieuwe prompt of bestanden."
            )
        root = args.resume.resolve()
        owner = _post_owner(root)
        project = load(root / "project.json")
        if args.max_extra_ai is not None:
            project["max_extra_ai"] = args.max_extra_ai
            save(root / "project.json", project)
    else:
        if not (args.prompt or "").strip() or args.duration < 1:
            parser.error("Geef een prompt en een positieve duur in seconden.")
        if args.music and not args.music.is_file():
            parser.error("Het gekozen geluidsbestand bestaat niet.")
        try:
            owner = None if args.output else _project(args.project)
            root = args.output.resolve() if args.output else owner.post_path("reel-" + stamp())
        except ValueError as exc:
            parser.error(str(exc))
        if root.exists():
            parser.error(f"{root} bestaat al. Gebruik --resume voor een bestaande productie.")
        root.mkdir(parents=True)
        music = None
        if args.music:
            music = "music/track" + args.music.suffix.lower()
            (root / "music").mkdir()
            shutil.copyfile(args.music, root / music)
        project = {
            "prompt": args.prompt.strip(),
            "mode": args.mode,
            "duration": args.duration,
            "width": W,
            "height": H,
            "voice": "",
            "blueprint": None,
            "model": args.model,
            "music": music,
            "max_extra_ai": 2 if args.max_extra_ai is None else args.max_extra_ai,
        }
        if owner:
            from instarocket.studio.workspace import register_cli

            register_cli(owner, root.name, project)
        save(root / "project.json", project)
    print(f"InstaRocket  |  {project['mode']}  |  {project['duration']} s  |  {root}", flush=True)
    (root / "assets").mkdir(exist_ok=True)
    log = Journal(root, project["model"])
    log.event("run", project=project, resume=bool(args.resume))
    success = False
    try:
        board = storyboard(log, project["prompt"], project["duration"], project["mode"])
        generate(log, board)
        from instarocket.generation.media import collect, export

        candidates, sheet = collect(log, board)
        selection = edit(log, project["prompt"], board, candidates, sheet)
        with log.track("Bronvermelding en publicatietekst"):
            if (root / "review.json").exists():
                log.event("review", changes=load(root / "review.json"))
            scenes = export(root, board, candidates, selection)
        from instarocket.rendering.render import render

        render(log, load(root / "project.json"), board, scenes)
        success = True
    except Exception as exc:  # noqa: BLE001 - command boundary, retain traceback and return exit code 1
        log.event("failure", message=str(exc), traceback=traceback.format_exc())
        print(f'Fout: {exc}\nHervat met: python main.py --resume "{root}"', file=sys.stderr)
    finally:
        log.event("finished", success=success)
        total = log.flush()
        if owner:
            from instarocket.studio.workspace import refresh_post

            refresh_post(owner, root.name)
        print(
            f"Totaal {total['total_tokens']:,} gemeten tokens | API-schatting USD {total['estimated_usd']:.5f}"
        )
        if total["unknown_steps"]:
            print("Ontbrekende metingen voor stappen", total["unknown_steps"])
        from instarocket.diagnostics.report import report

        report(root)
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
