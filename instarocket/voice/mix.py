"""Fit local WAV narration to the camera cuts, then mix it over stereo music."""

import wave

import numpy as np

from instarocket.rendering.sound import RATE
from instarocket.rendering.video import FPS, frame_cuts, run

MAX_TEMPO = 1.43
LEAD = round(0.12 * RATE)
TAIL = round(0.16 * RATE)
DUCK = 0.24


def _level(samples, target, peak):
    """Set RMS level without allowing a sharp transient to overload the mix."""
    rms = np.sqrt(np.mean(samples**2, dtype=np.float64))
    if rms:
        samples *= min(target / rms, peak / np.max(np.abs(samples)))


def _spoken_range(path, index):
    """Identify audible PCM speech, keeping a little air around the syllables."""
    with wave.open(str(path), "rb") as wav:
        if wav.getnchannels() != 1 or wav.getsampwidth() != 2:
            raise ValueError(
                f"Scène {index:02} heeft een ongeldig spraakbestand. Verwacht mono 16-bit WAV."
            )
        rate = wav.getframerate()
        samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
    amplitude = np.abs(samples.astype(np.float32))
    active = np.flatnonzero(amplitude > max(2, 0.005 * amplitude.max(initial=0)))
    if not active.size:
        raise ValueError(f"Geen hoorbare spraak in scène {index:02}. Controleer de tekst.")
    start = max(0, int(active[0]) - round(rate * 0.025))
    stop = min(len(samples), int(active[-1]) + 1 + round(rate * 0.045))
    return start, stop, rate


def _speech(path, index, available, tail):
    start, stop, rate = _spoken_range(path, index)
    seconds = (stop - start) / rate
    ratio = seconds * RATE / available
    if ratio > MAX_TEMPO:
        shorten = max(1, round(100 * (1 - 1.28 / ratio)))
        raise ValueError(
            f"De voice-over in scène {index:02} duurt {seconds:.1f} s. "
            f"Kort de tekst met ongeveer {shorten}% in of verleng deze scène."
        )
    filters = [f"atrim=start_sample={start}:end_sample={stop}", f"aresample={RATE}"]
    if ratio > 1:
        # FFmpeg's time-stretch preserves pitch, with a small rounding variation
        # between input and output lengths. Leave 20 ms of extra room if possible.
        tempo = min(MAX_TEMPO, seconds * RATE / max(1, available - round(0.02 * RATE)))
        filters.append(f"atempo={tempo:.8f}")
    raw = run(
        "ffmpeg",
        "-v",
        "error",
        "-nostdin",
        "-i",
        path,
        "-af",
        ",".join(filters),
        "-f",
        "f32le",
        "-",
    )
    signal = np.frombuffer(raw, dtype="<f4").copy()
    if not signal.size:
        raise ValueError(f"Geen hoorbare spraak in scène {index:02}. Controleer de tekst.")
    if len(signal) > available + tail // 3:
        raise ValueError(f"Kort de laatste woorden van scène {index:02} iets in.")
    _level(signal, target=0.16, peak=0.78)
    edge = min(round(0.006 * RATE), len(signal) // 2)
    if edge:
        ramp = np.linspace(0, 1, edge)
        signal[:edge] *= ramp
        signal[-edge:] *= ramp[::-1]
    return signal


def _duck(envelope, start, end):
    """Use the quieter gain when the release overlaps the next sentence."""
    attack = min(start, LEAD)
    release = min(len(envelope) - end, round(0.34 * RATE))
    for pos, length, a, b in ((start - attack, attack, 1, DUCK), (end, release, DUCK, 1)):
        segment = envelope[pos : pos + length]
        ramp = a + (b - a) * (1 - np.cos(np.linspace(0, np.pi, length))) / 2
        np.minimum(segment, ramp, out=segment)
    envelope[start:end] = DUCK


def mix_audio(duration, scenes, paths, music, work):
    """Return a stereo 48 kHz WAV with exactly one audio slot per video scene."""
    cuts = [frame * RATE // FPS for frame in frame_cuts(scenes, duration)]
    total = cuts[-1]
    voice = np.zeros(total, dtype=np.float32)
    envelope = np.ones(total, dtype=np.float32)
    for index, (left, right, path) in enumerate(zip(cuts[:-1], cuts[1:], paths, strict=True), 1):
        if path is None:
            continue
        # Preserve space for a spoken word even on very short shots.
        start = left + min(LEAD, (right - left) // 12)
        tail = min(TAIL, (right - left) // 10)
        clip = _speech(path, index, right - tail - start, tail)
        end = start + len(clip)
        voice[start:end] = clip
        _duck(envelope, start, end)

    raw = run(
        "ffmpeg",
        "-v",
        "error",
        "-nostdin",
        "-stream_loop",
        -1,
        "-i",
        music,
        "-vn",
        "-t",
        duration,
        "-ar",
        RATE,
        "-ac",
        2,
        "-f",
        "f32le",
        "-",
    )
    decoded = np.frombuffer(raw, dtype="<f4").reshape(-1, 2)
    stereo = np.zeros((total, 2), dtype=np.float32)
    stereo[: len(decoded)] = decoded[:total]
    del raw, decoded
    _level(stereo, target=0.10, peak=0.72)
    if paths[-1] is not None:
        fade = min(total, round(0.55 * RATE))
        envelope[-fade:] *= np.linspace(1, 0, fade)
    stereo *= envelope[:, None]
    stereo += voice[:, None]
    peak = np.max(np.abs(stereo))
    if peak > 0.92:
        stereo *= 0.92 / peak
    target = work / "voice-mix.wav"
    with wave.open(str(target), "wb") as wav:
        wav.setparams((2, 2, RATE, total, "NONE", ""))
        for start in range(0, total, RATE):
            wav.writeframesraw(np.rint(stereo[start : start + RATE] * 32767).astype("<i2").tobytes())
    return target
