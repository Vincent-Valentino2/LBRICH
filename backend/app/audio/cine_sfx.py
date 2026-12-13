"""Sounds for Cinematic Storytelling: room tones and beds, one-shot hits, a drone and a sparse end-card piano.

Everything is synthesized (numpy / scipy) so a video can be finished with no sound library. To use a real
recording instead, put a file with the same name in media/cinematic/_sfx/ ("lighter-click.wav", "rain-window.mp3"):
it wins over the synthesized one. Beds are looped to any length; hits play once.

All functions return mono float32 at 48 kHz, peak-normalised to 1.0; the mixer sets levels.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
from scipy import signal

from app.config import settings

SR = 48000
CUSTOM = settings.media_dir / "cinematic" / "_sfx"
EXTS = (".wav", ".mp3", ".m4a", ".aac", ".ogg", ".flac")

# continuous sounds: looped under a scene or a shot
BEDS = {"office-hum", "fridge-hum", "room-tone-low", "waves-far", "hospital-hum", "drip-wind", "diner-murmur",
        "clock-room", "rain-window", "washer-spin-empty", "footsteps-corridor", "film-projector", "phonograph-crackle",
        "drone-low", "flame-breath", "cutlery"}
# one-shots: played at the start of a shot
HITS = {"lighter-click", "lid-close", "phone-ring-far", "chair-scrape", "punch-muffled", "water-spill", "drone-rise",
        "stinger-hit", "gunshot-room", "tinnitus", "knife-lift"}


def _sos(kind, f, order=2):
    return signal.butter(order, f, kind, fs=SR, output="sos")


def _lp(x, f):
    return signal.sosfilt(_sos("lowpass", f), x)


def _hp(x, f):
    return signal.sosfilt(_sos("highpass", f), x)


def _bp(x, lo, hi):
    return signal.sosfilt(_sos("bandpass", [lo, hi]), x)


def _env(n, attack, decay):
    t = np.arange(n) / SR
    return np.minimum(1, t / max(attack, 1e-4)) * np.exp(-t / max(decay, 1e-4))


def _hum(n, base, rng, buzz=0.3):
    t = np.arange(n) / SR
    tone = sum(np.sin(2 * np.pi * base * k * t) / k ** 1.4 for k in range(1, 7))
    return tone * 0.5 + _bp(rng.standard_normal(n), 2000, 7000) * buzz * 0.05


def _bed(name: str, n: int, rng) -> np.ndarray:
    t = np.arange(n) / SR
    noise = rng.standard_normal(n)
    if name == "office-hum":
        return _hum(n, 50, rng, 0.6) * 0.5 + _lp(noise, 300) * 0.4
    if name == "fridge-hum":
        return _hum(n, 60, rng, 0.2) * 0.6 * (0.85 + 0.15 * np.sin(2 * np.pi * 0.2 * t))
    if name == "room-tone-low":
        return _lp(noise, 180) * 1.0 + _hum(n, 50, rng, 0.0) * 0.05
    if name == "hospital-hum":
        return _hum(n, 50, rng, 1.0) * 0.5 + _bp(noise, 200, 900) * 0.15
    if name == "waves-far":
        swell = 0.35 + 0.65 * np.sin(np.pi * t / 7.0) ** 4
        return _lp(noise, 700) * swell
    if name == "drip-wind":
        wind = _bp(noise, 200, 1200) * (0.5 + 0.5 * _lp(rng.standard_normal(n), 0.3) * 40).clip(0.1, 1.5)
        drips = np.zeros(n)
        for i in np.flatnonzero(rng.random(n) < 0.7 / SR):
            k = np.arange(min(int(0.12 * SR), n - i))
            drips[i:i + len(k)] += np.sin(2 * np.pi * rng.uniform(900, 1600) * k / SR * (1 + k / SR * 4)) * np.exp(-k / SR * 40)
        return wind * 0.5 + drips * 0.8
    if name == "diner-murmur":
        env = np.clip(0.6 + 0.4 * _lp(rng.standard_normal(n), 2) * 20, 0.2, 1.2)
        return _bp(noise, 250, 1800) * env * 0.6 + _hum(n, 60, rng, 0.1) * 0.08
    if name == "clock-room":
        ticks = np.zeros(n)
        for i in range(0, n, SR):
            k = np.arange(min(int(0.02 * SR), n - i))
            ticks[i:i + len(k)] += _hp(rng.standard_normal(len(k)), 2500) * np.exp(-k / SR * 300)
        return ticks + _lp(noise, 200) * 0.2
    if name == "rain-window":
        hiss = _bp(noise, 400, 8000) * 0.5
        taps = _hp((rng.random(n) < 80 / SR) * rng.uniform(0.2, 1, n), 2500) * 1.2
        return hiss + taps
    if name == "washer-spin-empty":
        rot = 0.6 + 0.4 * np.sin(2 * np.pi * 1.3 * t)  # the drum turning
        return _lp(noise, 160) * rot * 1.2 + _hum(n, 45, rng, 0.0) * 0.25 * rot
    if name == "footsteps-corridor":
        steps = np.zeros(n)
        for i in range(int(0.2 * SR), n, int(0.62 * SR)):
            k = np.arange(min(int(0.25 * SR), n - i))
            hit = _lp(rng.standard_normal(len(k)), 900) * _env(len(k), 0.002, 0.04)
            steps[i:i + len(k)] += hit
        verb = signal.fftconvolve(steps, rng.standard_normal(int(0.6 * SR)) * np.exp(-np.arange(int(0.6 * SR)) / SR * 8) * 0.08)[:n]
        return steps + verb
    if name == "film-projector":
        clatter = (np.sin(2 * np.pi * 24 * t) > 0.6).astype(float)
        return _bp(noise, 800, 5000) * clatter * 0.6 + _lp(noise, 200) * 0.3
    if name == "phonograph-crackle":
        crackle = _hp((rng.random(n) < 30 / SR) * rng.uniform(-1, 1, n), 1500) * 1.5
        return crackle + _bp(noise, 1000, 6000) * 0.08 + np.sin(2 * np.pi * 0.75 * t) * 0.02
    if name == "drone-low":
        f = 41.2  # low E
        tone = sum(np.sin(2 * np.pi * f * k * t + k) * (0.6 ** k) for k in (1, 2, 3, 5))
        return tone * (0.75 + 0.25 * np.sin(2 * np.pi * t / 11.0)) + _lp(noise, 120) * 0.2
    if name == "flame-breath":
        return _bp(noise, 150, 1400) * np.clip(0.6 + 0.4 * _lp(rng.standard_normal(n), 3) * 25, 0.1, 1.4)
    if name == "cutlery":
        out = _lp(noise, 300) * 0.05
        for i in np.flatnonzero(rng.random(n) < 1.2 / SR):
            k = np.arange(min(int(0.25 * SR), n - i))
            out[i:i + len(k)] += np.sin(2 * np.pi * rng.uniform(2500, 4800) * k / SR) * np.exp(-k / SR * 30) * 0.6
        return out
    return np.zeros(n)


def _hit(name: str, rng) -> np.ndarray:
    def burst(sec, lo, hi, attack, decay):
        n = int(sec * SR)
        return _bp(rng.standard_normal(n), lo, hi) * _env(n, attack, decay)

    if name == "lighter-click":
        click = burst(0.05, 2000, 9000, 0.0005, 0.006)
        flint = burst(0.25, 3000, 10000, 0.002, 0.03) * 0.4
        out = np.zeros(int(0.5 * SR))
        out[:len(click)] += click
        out[int(0.06 * SR):int(0.06 * SR) + len(flint)] += flint
        return out
    if name == "lid-close":
        n = int(0.6 * SR)
        return _lp(rng.standard_normal(n), 700) * _env(n, 0.001, 0.05) + np.sin(2 * np.pi * 180 * np.arange(n) / SR) * _env(n, 0.001, 0.12) * 0.4
    if name == "phone-ring-far":
        n = int(2.4 * SR)
        t = np.arange(n) / SR
        ring = (np.sin(2 * np.pi * 440 * t) + np.sin(2 * np.pi * 480 * t)) * ((t % 1.2) < 0.8) * (np.sin(2 * np.pi * 20 * t) > 0)
        return _lp(ring, 2500) * 0.5
    if name == "chair-scrape":
        n = int(0.7 * SR)
        t = np.arange(n) / SR
        return _bp(rng.standard_normal(n), 300, 2500) * (np.sin(2 * np.pi * 35 * t) > 0) * np.sin(np.pi * t / 0.7)
    if name == "punch-muffled":
        n = int(0.5 * SR)
        t = np.arange(n) / SR
        return np.sin(2 * np.pi * (90 - 40 * t) * t) * _env(n, 0.001, 0.08) + _lp(rng.standard_normal(n), 400) * _env(n, 0.001, 0.03)
    if name == "water-spill":
        n = int(2.5 * SR)
        trickle = _bp(rng.standard_normal(n), 600, 4000) * np.clip(np.sin(np.pi * np.arange(n) / n), 0, 1)
        bubbles = np.zeros(n)
        for i in np.flatnonzero(rng.random(n) < 15 / SR):
            k = np.arange(min(int(0.03 * SR), n - i))
            bubbles[i:i + len(k)] += np.sin(2 * np.pi * rng.uniform(600, 1500) * (1 + k / SR * 20) * k / SR) * np.exp(-k / SR * 120)
        return trickle * 0.5 + bubbles * 0.5
    if name == "drone-rise":
        n = int(4.0 * SR)
        t = np.arange(n) / SR
        f = 55 * (1 + t / 4)
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * (t / 4) ** 2 + _bp(rng.standard_normal(n), 200, 2000) * (t / 4) ** 3 * 0.4
    if name == "stinger-hit":
        n = int(3.0 * SR)
        t = np.arange(n) / SR
        low = np.sin(2 * np.pi * 36 * t) * _env(n, 0.003, 0.9)
        metal = sum(np.sin(2 * np.pi * f * t) for f in (311, 466, 740, 1109)) * _env(n, 0.002, 0.6) * 0.15
        return low + metal + _lp(rng.standard_normal(n), 2000) * _env(n, 0.001, 0.05) * 0.6
    if name == "gunshot-room":
        n = int(2.0 * SR)
        crack = rng.standard_normal(n) * _env(n, 0.0002, 0.02)
        body = _lp(rng.standard_normal(n), 900) * _env(n, 0.001, 0.25)
        return crack + body * 0.8
    if name == "tinnitus":
        n = int(5.0 * SR)
        t = np.arange(n) / SR
        return np.sin(2 * np.pi * 6200 * t) * np.exp(-t / 2.2) * 0.25
    if name == "knife-lift":
        n = int(0.9 * SR)
        t = np.arange(n) / SR
        return np.sin(2 * np.pi * 5200 * t) * _env(n, 0.05, 0.3) * 0.3 + _bp(rng.standard_normal(n), 3000, 9000) * _env(n, 0.01, 0.08) * 0.5
    return np.zeros(int(0.1 * SR))


def piano(seconds: float, notes=(220.0, 261.63, 329.63), every: float = 2.4) -> np.ndarray:
    """A sparse three-note figure, repeated: the end card's only music."""
    n = int(seconds * SR)
    out = np.zeros(n)
    k = 0
    for start in np.arange(0.3, seconds, every):
        f = notes[k % len(notes)]
        i = int(start * SR)
        m = min(int(3.5 * SR), n - i)
        tt = np.arange(m) / SR
        tone = sum(np.sin(2 * np.pi * f * h * tt) * (0.5 ** (h - 1)) * np.exp(-tt * (1.2 + h * 0.6)) for h in (1, 2, 3, 4))
        out[i:i + m] += tone * np.minimum(1, tt / 0.004)
        k += 1
    return _norm(out)


def _norm(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, np.float32)
    return x / (np.max(np.abs(x)) or 1.0)


def _custom(name: str) -> Path | None:
    for ext in EXTS:
        f = CUSTOM / f"{name}{ext}"
        if f.exists():
            return f
    return None


def _decode(f: Path) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(f), "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).copy()


def _loop(x: np.ndarray, n: int) -> np.ndarray:
    """x repeated to n samples with short crossfades at the joins."""
    if len(x) >= n:
        return x[:n]
    xf = min(int(0.5 * SR), len(x) // 4)
    out = np.zeros(n, np.float32)
    pos = 0
    ramp = np.linspace(0, 1, xf, dtype=np.float32)
    while pos < n:
        seg = x.copy()
        if pos > 0:
            seg[:xf] *= ramp
        m = min(len(seg), n - pos)
        out[pos:pos + m] += seg[:m]
        pos += len(seg) - xf
    return out


_cache: dict[tuple[str, int], np.ndarray] = {}


def sound(name: str, seconds: float | None = None, seed: int = 1) -> np.ndarray:
    """A sound by name. Beds come back `seconds` long; hits at their own length."""
    key = (name, seed)
    if key not in _cache:
        f = _custom(name)
        rng = np.random.default_rng(seed)
        if f:
            _cache[key] = _norm(_decode(f))
        elif name in BEDS:
            _cache[key] = _norm(_bed(name, int(20 * SR), rng))  # 20 s, looped as needed
        else:
            _cache[key] = _norm(_hit(name, rng))
    x = _cache[key]
    if name in BEDS and seconds:
        return _loop(x, int(seconds * SR))
    return x
