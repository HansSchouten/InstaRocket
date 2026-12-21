"""InstaRocket command line."""

import argparse
import shutil
import sys
import traceback
from datetime import datetime
from pathlib import Path

from instarocket.diagnostics.log import PRICING, Journal
from instarocket.generation.plan import edit, generate, storyboard
from instarocket.storage import load, save


def main():
    parser = argparse.ArgumentParser(description="Maak een Reel met lokale Codex en FFmpeg.")
    parser.add_argument("prompt", nargs="?", help="Wat moet de Reel laten zien?")
    parser.add_argument("--duration", type=int, default=30, help="Hele seconden, 12 t/m 60")
    parser.add_argument("--mode", choices=["hybrid", "web", "ai"], default="hybrid")
    parser.add_argument(
        "--model", default="gpt-6.3-astra", choices=list(load(PRICING)["per_million"])
    )
    parser.add_argument("--output", type=Path, help="Nieuwe uitvoermap")
    parser.add_argument(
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
        if args.prompt or args.output or args.music or not (args.resume / "project.json").is_file():
            parser.error(
                "Gebruik --resume met een bestaande projectmap zonder nieuwe prompt of bestanden."
            )
        root = args.resume.resolve()
        project = load(root / "project.json")
        if args.max_extra_ai is not None:
            project["max_extra_ai"] = args.max_extra_ai
            save(root / "project.json", project)
    else:
        if not (args.prompt or "").strip() or not 12 <= args.duration <= 60:
            parser.error("Geef een prompt en een duur van 12 t/m 60 seconden.")
        if args.music and not args.music.is_file():
            parser.error("Het gekozen geluidsbestand bestaat niet.")
        root = (
            args.output or Path("output") / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        ).resolve()
        if root.exists():
            parser.error(f"{root} bestaat al. Gebruik --resume voor een bestaande productie.")
        root.mkdir(parents=True)
        project = {
            "prompt": args.prompt,
            "mode": args.mode,
            "duration": args.duration,
            "model": args.model,
            "music": str(args.music.resolve()) if args.music else None,
            "max_extra_ai": 2 if args.max_extra_ai is None else args.max_extra_ai,
        }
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
