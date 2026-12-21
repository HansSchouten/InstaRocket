"""Canvas validation, shared frame boundaries and the FFmpeg subprocess runner."""

import subprocess

FPS = 30
W, H = 1080, 1920


def validate_dimensions(width, height):
    """Validate a square-pixel canvas suitable for H.264 with 4:2:0 chroma."""
    if not all(type(v) is int and 360 <= v <= 2160 and v % 2 == 0 for v in (width, height)):
        raise ValueError("Kies voor breedte en hoogte even aantallen pixels van 360 t/m 2160.")
    if width > 2 * height or height > 2 * width:
        raise ValueError("De beeldverhouding moet tussen 1:2 en 2:1 liggen.")
    if width * height > 4_200_000:
        raise ValueError("Kies een resolutie van maximaal 4,2 megapixels.")
    return width, height


def run(*args, timeout=600):
    result = subprocess.run(
        [str(x) for x in args],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=timeout,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(f"{args[0]}: " + result.stderr.decode("utf-8", "replace")[-2000:])
    return result.stdout


def frame_cuts(scenes, duration):
    """Return shared video and narration boundaries in output frames."""
    count = len(scenes)
    if not count:
        raise ValueError("Er ontbreken scènes op de tijdlijn.")
    if all("frames" in scene for scene in scenes):
        cuts = [0]
        for scene in scenes:
            cuts.append(cuts[-1] + scene["frames"])
        if cuts[-1] != round(duration * FPS) or any(
            type(scene["frames"]) is not int or scene["frames"] < 9 for scene in scenes
        ):
            raise ValueError("Ongeldige tijdlijn. Elke scène moet minstens 0,3 seconde duren.")
        return cuts
    return [round(i * duration * FPS / count) for i in range(count + 1)]
