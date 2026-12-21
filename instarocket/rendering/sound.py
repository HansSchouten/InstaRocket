"""A small original instrumental score with eight beats per phrase."""

import math
import wave

import numpy as np

RATE = 48000


def score(path, duration, count, mood):
    rng = np.random.default_rng(42)
    beat = duration / (count * 8)
    stereo = np.zeros((round(duration * RATE), 2), dtype=np.float32)
    intensity = {"calm": 0.44, "bright": 0.82, "pulse": 1.0}.get(mood, 0.75)

    def mix(start, seconds, synth, pan=0.0):
        pos = max(0, round(RATE * start))
        end = min(len(stereo), pos + round(RATE * seconds))
        if end <= pos:
            return
        t = np.arange(end - pos) / RATE
        wavelet = synth(t) * np.minimum(1, t * 900) * np.clip((seconds - t) * 48, 0, 1)
        stereo[pos:end, 0] += wavelet * math.sqrt(1 - pan)
        stereo[pos:end, 1] += wavelet * math.sqrt(1 + pan)

    # Offset a few attacks and gently detune partials for a plucked, resonant timbre.
    def pluck(pos, midi, level, pan):
        w = 2 * np.pi * 440 * (2 ** ((midi - 69) / 12))

        def voice(t):
            phase = w * t + 0.6 * np.sin(w * t * 2.01) * np.exp(-22 * t)
            tone = np.sin(phase) + 0.4 * np.sin(2.003 * phase) * np.exp(-2 * t)
            tone += 0.23 * np.sin(3.008 * phase) * np.exp(-4 * t) + 0.11 * np.sin(
                5.02 * phase
            ) * np.exp(-7 * t)
            return level * tone * np.exp(-t * 2.45) * (1 - np.exp(-420 * t))

        mix(pos, 2.4, voice, pan)

    phrases = [
        [(0, 74), (1.5, 81), (2, 83), (3, 81), (4.5, 78), (5.5, 76), (6, 74)],
        [(0, 71), (1, 74), (1.5, 76), (3.5, 78), (4, 81), (6.5, 76)],
        [(0, 74), (0.5, 76), (1.5, 78), (2, 81), (4, 83), (5.5, 81), (7, 78)],
        [(0, 76), (2, 69), (2.5, 71), (4, 74), (5, 76), (6, 69)],
    ]
    harmony = [(38, 57, 62, 66), (35, 54, 57, 62), (31, 50, 59, 62), (33, 52, 59, 62)]
    for i in range(count):
        start = i * beat * 8
        chord = harmony[i % 4] if i != count - 1 else harmony[0]
        for j, key in enumerate(chord):
            f = 440 * 2 ** ((key - 69) / 12)

            def pad(t, f=f, j=j):
                env = (1 - np.exp(-5 * t)) * np.clip((beat * 8 + 0.9 - t) / 1.1, 0, 1)
                return (
                    (0.18 if not j else 0.064)
                    * env
                    * (
                        np.sin(2 * np.pi * f * t)
                        + 0.48 * np.sin(2 * np.pi * (f * 1.003) * t)
                        + 0.19 * np.sin(4 * np.pi * f * t)
                    )
                )

            mix(start, beat * 8 + 0.9, pad, [-0.02, -0.48, 0.45, 0.1][j])
        melody = (
            phrases[i % 4] if i != count - 1 else [(0, 81), (1.5, 78), (2, 76), (3, 74), (4, 62)]
        )
        for tick, key in melody:
            pluck(
                start + beat * tick + 0.009,
                key,
                0.235 if tick % 2 == 0 else 0.15,
                rng.uniform(-0.38, 0.38),
            )
        for tick in [0, 2.5, 4, 5.5, 7]:
            if (i == 0 and tick != 0) or (i == count - 1 and tick > 2):
                continue
            mix(
                start + beat * tick,
                0.45,
                lambda t: (
                    0.54
                    * intensity
                    * np.sin(2 * np.pi * (54 * t + 2.2 * (1 - np.exp(-34 * t))))
                    * np.exp(-10 * t)
                ),
            )
        if i not in (0, count - 1):
            for tick in [2, 6]:
                mix(
                    start + beat * tick,
                    0.23,
                    lambda t: (
                        intensity
                        * (
                            0.1 * rng.normal(size=len(t)) * np.exp(-35 * t)
                            + 0.16 * np.sin(2 * np.pi * 369 * t) * np.exp(-26 * t)
                        )
                    ),
                    0.12,
                )
            for tick in np.arange(0.5, 8, 1):
                mix(
                    start + beat * tick,
                    0.12,
                    lambda t: (
                        intensity * 0.036 * np.diff(rng.normal(size=len(t) + 1)) * np.exp(-36 * t)
                    ),
                    -0.26,
                )
        if i:

            def air(t):
                wind = np.convolve(rng.normal(size=len(t)), np.hanning(55) / 22, mode="same")
                return 0.18 * wind * np.sin(np.pi * t / 0.85) ** 3

            mix(start - 0.48, 0.85, air, 0.35 * (-1) ** i)
    for delay, level in [(beat * 0.75, 0.115), (beat * 1.5, 0.075), (0.035, 0.095)]:
        n = round(delay * RATE)
        stereo[n:] += level * stereo[:-n, ::-1]
    stereo *= 1.24
    np.tanh(stereo, out=stereo)
    stereo *= 0.84 / max(stereo.max(), -stereo.min(), 0.001)
    fade = min(RATE, len(stereo))
    stereo[-fade:] *= np.linspace(1, 0, fade)[:, None] ** 1.4
    with wave.open(str(path), "wb") as file:
        file.setparams((2, 2, RATE, len(stereo), "NONE", ""))
        for start in range(0, len(stereo), RATE):
            file.writeframesraw(np.round(stereo[start : start + RATE] * 32767).astype("<i2").tobytes())
