"""Effects clips: a still brought to life with light, flame, smoke and film effects, no AI video needed.

For shots where nothing has to *act* (a fluorescent tube flickering, a lighter flame, dust in a light shaft,
streetlights passing over a face, an old projector), these look more controlled than a generated clip and cost
nothing. Every clip gets a slow push-in and fine film grain on top of its effects.

Effects (a shot lists one or more in its "fx"):
  flicker      fluorescent light: a few short dips in brightness, faint hum
  flame        the brightest warm spot breathes: its glow lights the frame in uneven pulses
  flame-out    as flame, then it gutters and dies and the frame falls to darkness
  smoke        slow drifting haze
  dust         motes floating up through the light
  sweep        warm light bands passing across the frame, like streetlights from a moving car
  shadow-sway  a soft shadow swaying on the wall
  rain-shadow  streaks of rain shadow sliding down
  projector    uneven projector-light flicker at film cadence
  oldfilm      silent-film look: exposure flicker, gate weave, scratches, specks
"""

from __future__ import annotations

import math
import random
import subprocess
from pathlib import Path
from typing import Callable

import numpy as np
from PIL import Image
from scipy import ndimage

from app.video.ffmpeg import FFMPEG
from app.video.loop import Particles, cover

W, H, FPS = 1280, 720, 24
EFFECTS = ("flicker", "flame", "flame-out", "smoke", "dust", "sweep", "shadow-sway", "rain-shadow", "projector", "oldfilm")


class Wobble:
    """Smooth random signal in [-1, 1]: random knots every `step` seconds, cosine-interpolated."""

    def __init__(self, seconds: float, step: float, rnd: random.Random):
        self.step = step
        self.k = [rnd.uniform(-1, 1) for _ in range(int(seconds / step) + 3)]

    def __call__(self, t: float) -> float:
        i, f = divmod(t / self.step, 1)
        i = int(i) % (len(self.k) - 1)  # wraps, so it can be sampled faster than real time
        a, b = self.k[i], self.k[i + 1]
        return a + (b - a) * (1 - math.cos(math.pi * f)) / 2


def _noise(h: int, w: int, rnd: np.random.Generator, scales=(48, 16, 6)) -> np.ndarray:
    """Soft fractal noise in [0, 1]."""
    out = np.zeros((h, w), np.float32)
    for i, s in enumerate(scales):
        out += ndimage.gaussian_filter(rnd.random((h, w), dtype=np.float32), s, mode="wrap") * (0.5 ** i)
    out -= out.min()
    return out / max(out.max(), 1e-6)


def _flame_spot(img: np.ndarray) -> tuple[float, float, float, np.ndarray]:
    """(x, y, radius, mask) of the brightest warm blob: the flame."""
    r, g, b = img[..., 0], img[..., 1], img[..., 2]
    lum = 0.3 * r + 0.59 * g + 0.11 * b
    warm = lum * (r > b * 1.05)
    thr = max(np.percentile(warm, 99.7), 0.55)
    cand = warm >= thr
    if not cand.any():
        y, x = np.unravel_index(np.argmax(lum), lum.shape)
        cand = np.zeros_like(lum, bool)
        cand[y, x] = True
    lab, n = ndimage.label(cand)
    if n > 1:
        sizes = ndimage.sum(cand, lab, range(1, n + 1))
        cand = lab == (1 + int(np.argmax(sizes)))
    ys, xs = np.nonzero(cand)
    area = len(xs)
    mask = ndimage.gaussian_filter(ndimage.binary_dilation(cand, iterations=4).astype(np.float32), 4)
    return float(xs.mean()), float(ys.mean()), max(40.0, math.sqrt(area) * 4), mask[..., None]


def _radial(x: float, y: float, radius: float) -> np.ndarray:
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d2 = ((xx - x) ** 2 + (yy - y) ** 2) / (radius ** 2)
    return np.exp(-d2)[..., None]


def make_fx_clip(still: Path, out: Path, *, seconds: float, fx: list[str], seed: int = 7,
                 on_progress: Callable[[float], None] | None = None) -> Path:
    bad = [e for e in fx if e not in EFFECTS]
    if bad:
        raise ValueError(f"unknown effects {bad}; known: {', '.join(EFFECTS)}")
    n = max(1, round(seconds * FPS))
    rnd = random.Random(seed)
    nrnd = np.random.default_rng(seed)
    big = cover(Image.open(still).convert("RGB"), int(W * 1.06), int(H * 1.06))
    ref = np.asarray(cover(Image.open(still).convert("RGB"), W, H), np.float32) / 255

    # ---- per-effect state ----
    flame = None
    if {"flame", "flame-out"} & set(fx):
        fxp, fyp, fr, fmask = _flame_spot(ref)
        flame = dict(glow=_radial(fxp, fyp, fr * 3.2), near=_radial(fxp, fyp, fr * 1.2), mask=fmask,
                     w1=Wobble(seconds, 0.09, rnd), w2=Wobble(seconds, 0.35, rnd))
    dips = []
    if "flicker" in fx:  # 2-4 short dips, sometimes a double blink
        for _ in range(rnd.randint(2, 4)):
            t0 = rnd.uniform(0.4, max(0.5, seconds - 0.6))
            dips.append((t0, rnd.uniform(0.05, 0.14), rnd.uniform(0.55, 0.85)))
            if rnd.random() < 0.4:
                dips.append((t0 + rnd.uniform(0.12, 0.25), rnd.uniform(0.04, 0.08), rnd.uniform(0.6, 0.9)))
    haze = _noise(H * 2, W, nrnd, (60, 22, 8)) if "smoke" in fx else None
    dust = None
    if "dust" in fx:  # bigger, brighter motes than the lo-fi loop's: they're the whole effect here
        dust = Particles("dust", W, H, seconds * 2.5, seed=seed)
        for p in dust.p:
            p["s"] = 0.8 + 1.4 * p["s"]
    streaks = None
    if "rain-shadow" in fx:
        s = nrnd.random((H * 2, W // 3 + 1), dtype=np.float32) ** 10
        s = ndimage.gaussian_filter(s, (28, 1.5))
        streaks = np.repeat(s / max(s.max(), 1e-6), 3, axis=1)[:, :W]
    sway = Wobble(seconds, 1.4, rnd) if "shadow-sway" in fx else None
    proj = Wobble(seconds, 1 / 18, rnd) if "projector" in fx else None
    film = Wobble(seconds, 1 / 12, rnd) if "oldfilm" in fx else None
    scratches = [(rnd.uniform(0, W), rnd.uniform(0, seconds), rnd.uniform(0.3, 1.2)) for _ in range(9)] if film else []
    lum_ref = (0.3 * ref[..., 0] + 0.59 * ref[..., 1] + 0.11 * ref[..., 2])[..., None]
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)

    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp.mp4")
    proc = subprocess.Popen([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                             "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium",
                             "-crf", "18", "-tune", "film", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(tmp)],
                            stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin
    for i in range(n):
        t, u = i / FPS, i / n
        z = 1.0 + 0.04 * u  # slow push-in
        cw, ch = int(big.width / 1.06 / z * 1.0), int(big.height / 1.06 / z * 1.0)
        jx = jy = 0
        if film:  # gate weave
            jx, jy = rnd.randint(-2, 2), rnd.randint(-2, 1)
        ox, oy = (big.width - cw) // 2 + jx, (big.height - ch) // 2 + jy
        f = np.asarray(big.crop((ox, oy, ox + cw, oy + ch)).resize((W, H), Image.BILINEAR), np.float32) / 255

        if flame:
            life = 1.0
            if "flame-out" in fx and u > 0.55:  # gutters, then dies
                k = (u - 0.55) / 0.45
                life = max(0.0, 1 - k ** 0.7) * (1 + 0.5 * flame["w1"](t * 3) * (1 - k))
            pulse = 0.5 * flame["w1"](t) + 0.5 * flame["w2"](t)  # fast + slow
            gain = (0.16 * pulse) * life
            warm = np.array([1.0, 0.62, 0.25], np.float32)
            f = f + flame["glow"] * warm * gain * 0.55 + flame["near"] * warm * gain * 0.6
            if life < 1:
                f = f * (1 - flame["mask"] * (1 - life)) * (0.25 + 0.75 * life ** 0.5)
        if dips:
            m = 1.0
            for t0, d, depth in dips:
                if t0 <= t < t0 + d:
                    m = min(m, depth)
            m *= 1 + 0.006 * math.sin(2 * math.pi * 50 * t)  # mains hum
            f = f * m
        if haze is not None:
            off = int((t / seconds) * H * 0.6)
            sl = np.roll(haze[off:off + H], int(30 * math.sin(t * 0.4)), axis=1)[..., None]
            a = 0.26 * sl * (0.6 + 0.4 * (1 - yy[..., None] / H))
            f = f * (1 - a) + a * 0.72
        if streaks is not None:
            off = int((t * 160) % H)
            f = f * (1 - 0.5 * streaks[off:off + H][..., None])
        if sway:
            cx = W * 0.68 + W * 0.13 * sway(t)
            blob = np.exp(-(((xx - cx) / (W * 0.09)) ** 2 + ((yy - H * 0.45) / (H * 0.40)) ** 2))[..., None]
            f = f * (1 - 0.55 * blob)
        if "sweep" in fx:
            period = 2.2
            band = np.zeros((H, W, 1), np.float32)
            for k in (0, 1):
                ph = ((t + k * period / 2) % period) / period
                cx = -0.3 * W + 1.6 * W * ph
                band += np.exp(-(((xx - cx - 0.25 * (yy - H / 2)) / (W * 0.07)) ** 2))[..., None]
            f = f + band * np.array([1.0, 0.6, 0.28], np.float32) * 0.22 * (0.35 + lum_ref)
        if proj:
            f = f * (1 + 0.10 * proj(t) * (0.3 + lum_ref))
        if film:
            f = f * (1 + 0.09 * film(t))
            for sx, st, sd in scratches:
                if st <= t < st + sd:
                    x = int(sx + 6 * math.sin(t * 9))
                    f[:, max(0, x):x + 1] = f[:, max(0, x):x + 1] * 0.6 + 0.4 * 0.9
            for _ in range(rnd.randint(0, 3)):  # specks
                px, py, r = rnd.randint(0, W - 1), rnd.randint(0, H - 1), rnd.randint(1, 3)
                f[max(0, py - r):py + r, max(0, px - r):px + r] = rnd.choice([0.05, 0.85])
        if dust is not None:
            layer = np.asarray(dust.draw(t + 1.0), np.float32) / 255
            a = np.minimum(1, layer[..., 3:4] * 2.2)
            f = f * (1 - a) + layer[..., :3] * a

        f = f + nrnd.normal(0, 0.028 if film else 0.016, (H, W, 1)).astype(np.float32)  # grain
        proc.stdin.write((np.clip(f, 0, 1) * 255).astype(np.uint8).tobytes())
        if on_progress and i % FPS == 0:
            on_progress(u)
    proc.stdin.close()
    err = proc.stderr.read().decode() if proc.stderr else ""
    if proc.wait() != 0:
        raise RuntimeError(f"effects clip encode failed: {err[-600:]}")
    tmp.replace(out)
    return out
