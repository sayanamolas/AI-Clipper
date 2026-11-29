"""Audio-energy analysis: a cheap proxy for excitement, laughter and emphasis."""
import subprocess

import numpy as np


def energy_profile(video, sr=16000):
    """Loudness in dB for every second of the video."""
    raw = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-i", str(video), "-vn", "-ac", "1",
         "-ar", str(sr), "-f", "s16le", "-"],
        capture_output=True, check=True).stdout
    a = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    n = len(a) // sr
    if n == 0:
        return np.zeros(1)
    rms = np.sqrt((a[:n * sr].reshape(n, sr) ** 2).mean(axis=1) + 1e-10)
    return 20 * np.log10(rms + 1e-6)


def _mean(prof, s, e):
    i, j = int(s), max(int(e), int(s) + 1)
    seg = prof[i:j]
    return float(seg.mean()) if len(seg) else float(prof.mean())


def flag_segments(segs, prof, pct=75):
    """True for transcript segments louder than the pct-th percentile."""
    thr = np.percentile(prof, pct)
    return [bool(_mean(prof, s["start"], s["end"]) >= thr) for s in segs]


def clip_energy_pct(prof, start, end):
    """0-100: how loud this clip is compared with the rest of the video."""
    return float((prof < _mean(prof, start, end)).mean() * 100)
