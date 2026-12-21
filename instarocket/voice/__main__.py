"""Install Piper voices or precompute short audio comparisons for the dashboard."""

import argparse

from .catalog import PIPER, VOICES
from .demos import prepare, voice_options
from .synthesis import install

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--demos", action="store_true", help="Maak ontbrekende stemvoorbeelden."
    )
    parser.add_argument(
        "--refresh", action="store_true", help="Meet de stemmen opnieuw."
    )
    parser.add_argument(
        "--voice", action="append", choices=VOICES, help="Beperk tot deze stem."
    )
    args = parser.parse_args()
    if args.demos or args.refresh:
        prepare(
            args.voice or [row["id"] for row in voice_options()], refresh=args.refresh
        )
    else:
        for key in args.voice or PIPER:
            print(install(key), flush=True)
