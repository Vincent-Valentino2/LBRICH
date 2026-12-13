"""Seamless ambience loops (rain, vinyl, fireplace, café, waves, night, city)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from scipy import signal

from app.audio.wav import write_wav

SR = 44100
LOOP = 32.0  # seconds; FFmpeg loops it under the whole mix


def _bp(x, lo, hi):
    return signal.sosfilt(signal.butter(2, [lo, hi], "bandpass", fs=SR, output="sos"), x)


def _lp(x, f):
    return signal.sosfilt(signal.butter(2, f, "lowpass", fs=SR, output="sos"), x)


def _hp(x, f):
    return signal.sosfilt(signal.butter(2, f, "highpass", fs=SR, output="sos"), x)


def _brown(n, rng):
    b = np.cumsum(rng.standard_normal(n))
    b -= signal.sosfilt(signal.butter(1, 5, "lowpass", fs=SR, output="sos"), b)  # remove drift
    return b / (np.max(np.abs(b)) or 1)


def _events(n, rate_per_sec, rng):
    return (rng.random(n) < rate_per_sec / SR).astype(float)


def _render(kind: str, n: int, rng) -> np.ndarray:
    t = np.arange(n) / SR
    if kind == "rain":
        hiss = _bp(rng.standard_normal(n), 500, 9000) * 0.35
        drops = _hp(_events(n, 60, rng) * rng.uniform(0.3, 1, n), 3000) * 0.6
        return hiss + drops
    if kind == "vinyl":
        hiss = _bp(rng.standard_normal(n), 1500, 9000) * 0.06
        crackle = _hp(_events(n, 25, rng) * rng.uniform(-1, 1, n), 2000) * 0.9
        return hiss + crackle
    if kind == "fireplace":
        roar = _lp(_brown(n, rng), 600) * 0.8
        pops = _bp(_events(n, 6, rng) * rng.uniform(0.4, 1, n), 1500, 6000) * 3
        return roar + pops
    if kind == "cafe":
        env = 0.6 + 0.4 * _lp(rng.standard_normal(n), 2) * 20
        murmur = _bp(rng.standard_normal(n), 250, 1800) * np.clip(env, 0.2, 1.2) * 0.4
        clinks = np.zeros(n)
        for i in np.flatnonzero(_events(n, 0.4, rng)):
            k = np.arange(min(int(0.3 * SR), n - i))
            clinks[i : i + len(k)] += np.sin(2 * np.pi * rng.uniform(2500, 4200) * k / SR) * np.exp(-k / SR * 25) * 0.15
        return murmur + clinks
    if kind == "waves":
        swell = 0.5 + 0.5 * np.sin(2 * np.pi * t / 8.0) ** 2  # 8 s period divides the 32 s loop
        return _lp(rng.standard_normal(n), 1200) * swell * 0.6
    if kind == "night":
        bed = _lp(rng.standard_normal(n), 400) * 0.08
        chirp = np.sin(2 * np.pi * 4600 * t) * (np.sin(2 * np.pi * 30 * t) > 0.6)
        gate = (np.sin(2 * np.pi * t / 2.0) > 0.3).astype(float)
        return bed + chirp * gate * 0.05
    if kind == "city":
        rumble = _lp(_brown(n, rng), 250)
        swell = 0.6 + 0.4 * np.sin(2 * np.pi * t / 16.0)
        return rumble * swell * 0.7
    return np.zeros(n)


def render_ambience(out: Path, kind: str, seed: int = 1) -> Path | None:
    if kind == "none":
        return None
    rng = np.random.default_rng(seed)
    xf = int(2.0 * SR)
    n = int(LOOP * SR)
    left = _render(kind, n + xf, rng)
    right = _render(kind, n + xf, np.random.default_rng(seed + 1))
    stereo = np.stack([left, right], axis=1)
    # seamless: crossfade the tail into the head
    fade = np.linspace(0, 1, xf)[:, None]
    stereo[:xf] = stereo[:xf] * fade + stereo[n : n + xf] * (1 - fade)
    stereo = stereo[:n]
    stereo *= 0.7 / (np.max(np.abs(stereo)) or 1)
    return write_wav(out, stereo, SR)
