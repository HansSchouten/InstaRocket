"""Fit local WAV narration to camera cuts and optionally mix in background music."""

import math
import wave

import numpy as np

from instarocket.rendering.video import FPS, frame_cuts, run

RATE = 48000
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


def _stretch(path, start, stop, tempo):
    filters = [f"atrim=start_sample={start}:end_sample={stop}", f"aresample={RATE}"]
    if tempo > 1:
        # Above 2x atempo skips samples. Chain pitch-preserving stages instead.
        stages = math.ceil(math.log2(tempo))
        filters.extend([f"atempo={tempo ** (1 / stages):.10f}"] * stages)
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
    return np.frombuffer(raw, dtype="<f4").copy()


def _speech(path, index, available):
    start, stop, rate = _spoken_range(path, index)
    samples = (stop - start) * RATE / rate
    # Spend the margins before speeding up a sentence. Allow for FFmpeg's
    # variable overlap between windows when compression is actually needed.
    target = available - min(round(0.02 * RATE), available // 16)
    tempo = samples / target if samples > available else 1
    signal = _stretch(path, start, stop, tempo)
    if len(signal) > available:
        # Refit from the original recording using the measured result.
        signal = _stretch(path, start, stop, tempo * len(signal) / target)
    if not signal.size:
        signal = _stretch(path, start, stop, 1)
    if not signal.size:
        raise ValueError(f"Geen hoorbare spraak in scène {index:02}. Controleer de tekst.")
    if len(signal) > available:
        # Even a single frame may be shorter than a time-stretch window.
        # Fit the residual across the whole clip rather than dropping its end.
        signal = np.interp(
            np.linspace(0, len(signal) - 1, available), np.arange(len(signal)), signal
        ).astype(np.float32)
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


def _music_track(music, duration, total):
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
    return stereo


def mix_audio(duration, scenes, paths, music, work):
    """Return a stereo 48 kHz WAV with exactly one audio slot per video scene."""
    cuts = [frame * RATE // FPS for frame in frame_cuts(scenes, duration)]
    total = cuts[-1]
    voice = np.zeros(total, dtype=np.float32)
    envelope = np.ones(total, dtype=np.float32) if music is not None else None
    for index, (left, right, path) in enumerate(zip(cuts[:-1], cuts[1:], paths, strict=True), 1):
        if path is None:
            continue
        clip = _speech(path, index, right - left)
        slack = right - left - len(clip)
        start = left + min(LEAD, slack * LEAD // (LEAD + TAIL))
        end = start + len(clip)
        voice[start:end] = clip
        if envelope is not None:
            _duck(envelope, start, end)

    if envelope is None:
        stereo = np.broadcast_to(voice[:, None], (total, 2))
    else:
        stereo = _music_track(music, duration, total)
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
