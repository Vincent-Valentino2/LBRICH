"""Procedural lo-fi track generator (no GPU, no model download).

This is the first music provider. It produces real, royalty-free audio from
code: per-mood chord progressions, Rhodes-style keys, bass, swung drums, a
sparse melody, then lo-fi processing (low-pass, saturation, wobble, crackle).

Provider interface: `render_track(...) -> Path`. An open-source model
(MusicGen / Stable Audio Open / ACE-Step) can implement the same signature.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy import signal

from app.audio.wav import write_wav

SR = 44100

Q = {
    "maj7": [0, 4, 7, 11],
    "maj9": [0, 4, 7, 11, 14],
    "m7": [0, 3, 7, 10],
    "m9": [0, 3, 7, 10, 14],
    "dom7": [0, 4, 7, 10],
    "dom9": [0, 4, 7, 10, 14],
    "m11": [0, 3, 7, 10, 17],
    "sus2": [0, 2, 7, 11],
}

PROGRESSIONS = {
    "major_jazz": [(2, "m9"), (7, "dom9"), (0, "maj9"), (9, "m7")],
    "major_soft": [(0, "maj7"), (9, "m7"), (5, "maj7"), (7, "sus2")],
    "major_city": [(5, "maj7"), (4, "m7"), (2, "m7"), (0, "maj9")],
    "minor_soul": [(0, "m9"), (5, "m7"), (8, "maj7"), (7, "m7")],
    "minor_sad": [(0, "m7"), (8, "maj7"), (3, "maj7"), (10, "dom7")],
    "minor_night": [(0, "m11"), (10, "maj7"), (8, "maj7"), (7, "m7")],
}


@dataclass
class MoodSound:
    progressions: list[str]
    keys: list[int]  # MIDI root candidates (around C3–G3)
    cutoff: float  # low-pass Hz — lower = dustier
    drums: float  # 0 = none, 1 = full
    swing: float  # 0.5 straight .. 0.66 heavy
    melody: float  # chance of a melody note per beat
    lead: str = "keys"  # keys | bell | pluck
    pad: float = 0.0
    kick_808: bool = False
    crackle: float = 0.5
    wobble: float = 0.003
    extra: dict = field(default_factory=dict)


MOODS: dict[str, MoodSound] = {
    "study": MoodSound(["major_jazz", "major_soft"], [53, 55, 57, 50], 3400, 0.85, 0.58, 0.28),
    "rainy": MoodSound(["minor_soul", "minor_sad"], [50, 52, 55, 57], 2800, 0.7, 0.57, 0.22, pad=0.35),
    "sleep": MoodSound(["major_soft", "minor_night"], [48, 50, 53], 1800, 0.0, 0.5, 0.12, lead="bell", pad=0.6, crackle=0.3),
    "cozy": MoodSound(["major_jazz", "major_city"], [55, 57, 52], 3200, 0.75, 0.6, 0.25, lead="pluck"),
    "cafe": MoodSound(["major_jazz"], [53, 55, 58, 51], 4500, 0.8, 0.63, 0.35),
    "melancholy": MoodSound(["minor_sad", "minor_soul"], [50, 52, 49], 2500, 0.6, 0.56, 0.2, pad=0.4, wobble=0.005),
    "sunset": MoodSound(["major_city", "major_soft"], [55, 57, 59], 5000, 0.85, 0.55, 0.3, lead="pluck", pad=0.2),
    "midnight": MoodSound(["minor_night", "minor_soul"], [50, 52, 53], 4000, 0.9, 0.52, 0.24, lead="bell", pad=0.5, kick_808=True),
}


def mtof(m: float) -> float:
    return 440.0 * 2 ** ((m - 69) / 12)


def _t(sec: float) -> np.ndarray:
    return np.arange(int(sec * SR)) / SR


def _attack(t: np.ndarray, a: float = 0.005) -> np.ndarray:
    return np.clip(t / a, 0, 1)


# ---------------- instruments (cached per pitch/length) ----------------
@lru_cache(maxsize=512)
def epiano(m: int, dur: float) -> np.ndarray:
    f = mtof(m)
    t = _t(dur + 0.6)
    vib = 0.0015 * np.sin(2 * np.pi * 5.2 * t)
    ph = 2 * np.pi * f * (t + vib)
    tone = np.sin(ph) + 0.35 * np.sin(2 * ph) * np.exp(-t * 6) + 0.12 * np.sin(3 * ph) * np.exp(-t * 9)
    tine = 0.25 * np.sin(2 * np.pi * f * 7.1 * t) * np.exp(-t * 30)
    env = _attack(t) * np.exp(-t * 1.6)
    release = np.clip((dur + 0.6 - t) / 0.6, 0, 1)
    trem = 1 + 0.06 * np.sin(2 * np.pi * 4.3 * t)
    return (tone + tine) * env * release * trem * 0.22


@lru_cache(maxsize=256)
def bell(m: int, dur: float) -> np.ndarray:
    f = mtof(m)
    t = _t(dur + 1.2)
    tone = np.sin(2 * np.pi * f * t) + 0.4 * np.sin(2 * np.pi * f * 2.76 * t) * np.exp(-t * 3)
    return tone * _attack(t, 0.002) * np.exp(-t * 2.2) * 0.16


@lru_cache(maxsize=256)
def pluck(m: int, dur: float) -> np.ndarray:
    f = mtof(m)
    t = _t(dur + 0.4)
    tone = sum((0.6**k) * np.sin(2 * np.pi * f * (k + 1) * t) * np.exp(-t * (3 + 4 * k)) for k in range(5))
    return tone * _attack(t, 0.002) * 0.2


@lru_cache(maxsize=128)
def pad(m: int, dur: float) -> np.ndarray:
    f = mtof(m)
    t = _t(dur)
    tone = sum(np.sin(2 * np.pi * f * d * t + d) for d in (0.997, 1.0, 1.004))
    env = np.clip(t / 0.8, 0, 1) * np.clip((dur - t) / 0.8, 0, 1)
    return tone * env * 0.05


@lru_cache(maxsize=64)
def bass(m: int, dur: float) -> np.ndarray:
    f = mtof(m)
    t = _t(dur)
    tone = np.sin(2 * np.pi * f * t) + 0.25 * np.sin(4 * np.pi * f * t)
    env = _attack(t, 0.01) * np.clip((dur - t) / 0.08, 0, 1) * (0.7 + 0.3 * np.exp(-t * 3))
    return tone * env * 0.32


@lru_cache(maxsize=4)
def kick(is_808: bool) -> np.ndarray:
    t = _t(0.9 if is_808 else 0.35)
    f = 45 + 80 * np.exp(-t * (18 if is_808 else 30))
    ph = 2 * np.pi * np.cumsum(f) / SR
    env = np.exp(-t * (4 if is_808 else 11))
    return np.tanh(np.sin(ph) * env * 1.6) * 0.55


@lru_cache(maxsize=4)
def snare(variant: int) -> np.ndarray:
    t = _t(0.25)
    noise = np.random.default_rng(100 + variant).standard_normal(len(t))
    sos = signal.butter(2, [1200, 6000], "bandpass", fs=SR, output="sos")
    body = 0.4 * np.sin(2 * np.pi * 185 * t) * np.exp(-t * 25)
    return (signal.sosfilt(sos, noise) * np.exp(-t * 22) * 0.5 + body) * 0.4


@lru_cache(maxsize=4)
def hat(variant: int) -> np.ndarray:
    t = _t(0.06)
    noise = np.random.default_rng(200 + variant).standard_normal(len(t))
    sos = signal.butter(2, 7000, "highpass", fs=SR, output="sos")
    return signal.sosfilt(sos, noise) * np.exp(-t * 70) * 0.12


# ---------------- arrangement ----------------
def _add(buf: np.ndarray, sample: np.ndarray, start: int, gain: float = 1.0) -> None:
    if start >= len(buf) or start < 0:
        return
    end = min(len(buf), start + len(sample))
    buf[start:end] += sample[: end - start] * gain


def render_track(
    out: Path,
    *,
    mood_id: str,
    bpm: int,
    seconds: float,
    seed: str = "",
    fade_in: float = 1.5,
    fade_out: float = 3.0,
) -> Path:
    mood = MOODS.get(mood_id, MOODS["study"])
    rng = np.random.default_rng(int(hashlib.sha1(f"{mood_id}:{seed}:{bpm}".encode()).hexdigest()[:8], 16))

    beat = 60.0 / bpm
    bar = beat * 4
    n_bars = max(8, int(round(seconds / bar)))
    total = int((n_bars * bar + 2.0) * SR)
    keys = np.zeros(total)
    low = np.zeros(total)
    drums = np.zeros(total)
    lead_buf = np.zeros(total)
    kick_env = np.zeros(total)

    root = int(rng.choice(mood.keys))
    prog_name = str(rng.choice(mood.progressions))
    prog = PROGRESSIONS[prog_name]
    lead_fn = {"keys": epiano, "bell": bell, "pluck": pluck}[mood.lead]
    scale = [0, 2, 4, 7, 9] if prog_name.startswith("major") else [0, 3, 5, 7, 10]
    breakdown = set(range(n_bars // 2, n_bars // 2 + 4)) if n_bars >= 24 else set()

    def at(sec: float) -> int:
        return int(sec * SR)

    kick_s = kick(mood.kick_808)
    kenv = np.exp(-np.arange(int(0.25 * SR)) / SR * 12)

    for b in range(n_bars):
        t0 = b * bar
        deg, quality = prog[b % len(prog)]
        chord_root = root + deg
        intro = b < 2
        outro = b >= n_bars - 2
        no_drums = intro or outro or b in breakdown or mood.drums == 0

        # Keys: chord voiced above middle C; sometimes re-struck on beat 3.
        voicing = [chord_root + 12 + iv for iv in Q[quality][1:]]
        strum = rng.uniform(0.006, 0.02)
        hits = [0.0] if rng.random() < 0.55 else [0.0, 2.0 + (mood.swing - 0.5)]
        for h in hits:
            dur = (4 - h) * beat
            for i, m in enumerate(voicing):
                _add(keys, epiano(m, round(dur, 2)), at(t0 + h * beat + i * strum), rng.uniform(0.75, 1.0))
        if mood.pad:
            for m in voicing[:3]:
                _add(keys, pad(m, round(bar, 2)), at(t0), mood.pad)

        # Bass: root on 1, fifth/root pickups
        if not intro:
            _add(low, bass(chord_root - 12, round(beat * 2.5, 2)), at(t0))
            if rng.random() < 0.6:
                _add(low, bass(chord_root - 12 + 7, round(beat * 1.2, 2)), at(t0 + beat * 2.75), 0.8)

        # Drums on a swung 8th grid
        if not no_drums:
            for step in range(8):
                swing_off = (mood.swing - 0.5) * beat if step % 2 else 0.0
                pos = t0 + step * beat / 2 + swing_off + rng.normal(0, 0.006)
                if step in (0, 5) or (step == 3 and rng.random() < 0.25):
                    _add(drums, kick_s, at(pos), mood.drums)
                    _add(kick_env, kenv, at(pos))
                if step in (2, 6):
                    _add(drums, snare(int(rng.integers(0, 3))), at(pos), mood.drums * rng.uniform(0.8, 1.0))
                if rng.random() < 0.9:
                    _add(drums, hat(int(rng.integers(0, 3))), at(pos), mood.drums * rng.uniform(0.4, 1.0))

        # Sparse melody from the pentatonic over the chord
        if not intro:
            for beat_i in range(4):
                if rng.random() < mood.melody:
                    m = root + 24 + int(rng.choice(scale)) + (12 if rng.random() < 0.2 else 0)
                    pos = t0 + beat_i * beat + (beat / 2 if rng.random() < 0.4 else 0)
                    _add(lead_buf, lead_fn(m, round(beat * rng.choice([0.5, 1, 1.5]), 2)), at(pos), 0.7)

    # Sidechain-ish pump on keys from the kick
    duck = 1 - 0.28 * np.clip(kick_env, 0, 1)
    mix = (keys * duck + lead_buf) + low + drums

    # Lo-fi processing
    hp = signal.butter(2, 35, "highpass", fs=SR, output="sos")
    lp = signal.butter(2, mood.cutoff, "lowpass", fs=SR, output="sos")
    mix = signal.sosfilt(lp, signal.sosfilt(hp, mix))
    mix = np.tanh(mix * 1.4) / np.tanh(1.4)
    # tape wobble: slow amplitude + very light pitch drift via resample-free phase warp
    t = np.arange(total) / SR
    mix *= 1 + mood.wobble * 6 * np.sin(2 * np.pi * 0.35 * t)
    # vinyl crackle
    if mood.crackle:
        crackle = (rng.random(total) < 0.0004) * rng.uniform(-1, 1, total)
        crackle = signal.sosfilt(signal.butter(1, 2500, "highpass", fs=SR, output="sos"), crackle)
        mix += crackle * 0.05 * mood.crackle + rng.standard_normal(total) * 0.0015 * mood.crackle

    # Stereo: slight Haas widening of the keys bus
    keys_w = signal.sosfilt(lp, keys * duck + lead_buf) * 0.25
    d = int(0.012 * SR)
    left = mix.copy()
    right = mix.copy()
    right[d:] += keys_w[:-d] * 0.6
    left += keys_w * 0.6
    stereo = np.stack([left, right], axis=1)

    # Trim to requested length, fades, normalise
    n = int(seconds * SR)
    stereo = stereo[:n]
    fi, fo = int(fade_in * SR), int(fade_out * SR)
    stereo[:fi] *= np.linspace(0, 1, fi)[:, None]
    stereo[-fo:] *= np.linspace(1, 0, fo)[:, None]
    peak = np.max(np.abs(stereo)) or 1.0
    stereo *= 0.89 / peak  # ~ -1 dBFS
    return write_wav(out, stereo, SR)
