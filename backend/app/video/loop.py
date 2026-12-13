"""Render a short, perfectly seamless animated loop from a still image.

Every motion is periodic in the loop length (particles travel whole screen
heights, sways use integer cycles), so FFmpeg can repeat the clip forever.
"""

from __future__ import annotations

import math
import random
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from app.config import settings
from app.video.ffmpeg import FFMPEG


def cover(img: Image.Image, w: int, h: int) -> Image.Image:
    s = max(w / img.width, h / img.height)
    img = img.resize((math.ceil(img.width * s), math.ceil(img.height * s)), Image.LANCZOS)
    left, top = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((left, top, left + w, top + h))


def _vignette(w: int, h: int) -> Image.Image:
    y, x = np.ogrid[-1 : 1 : h * 1j, -1 : 1 : w * 1j]
    r = np.sqrt(x**2 * 0.8 + y**2)
    a = np.clip((r - 0.65) / 0.7, 0, 1) ** 1.6 * 150
    mask = np.zeros((h, w, 4), np.uint8)
    mask[..., 3] = a.astype(np.uint8)
    return Image.fromarray(mask, "RGBA")


class Particles:
    def __init__(self, kind: str, w: int, h: int, seconds: float, seed: int = 3):
        self.kind, self.w, self.h, self.T = kind, w, h, seconds
        rnd = random.Random(seed)
        n = {"rain": 420, "snow": 220, "stars": 160, "fireflies": 40, "dust": 90}.get(kind, 0)
        self.p = [
            dict(
                x=rnd.random() * w,
                y=rnd.random() * h,
                k=rnd.choice([3, 4, 5]) if kind == "rain" else 1,
                m=rnd.choice([1, 2]),
                ph=rnd.random() * 2 * math.pi,
                s=rnd.uniform(0.5, 1.0),
            )
            for _ in range(n)
        ]

    def draw(self, t: float) -> Image.Image | None:
        if not self.p:
            return None
        w, h, T = self.w, self.h, self.T
        layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        u = t / T
        for p in self.p:
            if self.kind == "rain":
                ln = 26 + 30 * p["s"]
                y = (p["y"] + p["k"] * (h + 60) * u) % (h + 60) - 60
                x = (p["x"] - 0.12 * y) % w
                d.line([(x, y), (x + 0.12 * ln * -1, y + ln)], fill=(210, 225, 255, int(70 + 80 * p["s"])), width=1)
            elif self.kind == "snow":
                y = (p["y"] + (h + 20) * u) % (h + 20) - 10
                x = (p["x"] + 22 * math.sin(2 * math.pi * p["m"] * u + p["ph"])) % w
                r = 1.5 + 2.5 * p["s"]
                d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, int(150 + 90 * p["s"])))
            elif self.kind == "stars":
                y = p["y"] * 0.55
                a = 0.5 + 0.5 * math.sin(2 * math.pi * p["m"] * u + p["ph"])
                r = 0.8 + 1.4 * p["s"]
                d.ellipse([p["x"] - r, y - r, p["x"] + r, y + r], fill=(255, 255,240, int(40 + 200 * a)))
            elif self.kind == "fireflies":
                x = p["x"] + 60 * math.sin(2 * math.pi * p["m"] * u + p["ph"])
                y = h * 0.55 + p["y"] * 0.4 + 40 * math.sin(2 * math.pi * (3 - p["m"]) * u + p["ph"] * 2)
                a = 0.5 + 0.5 * math.sin(2 * math.pi * 2 * u + p["ph"])
                for rr, aa in ((9, 0.15), (4, 0.4), (2, 1.0)):
                    d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=(255, 225, 140, int(255 * aa * a)))
            elif self.kind == "dust":
                y = (p["y"] - (h + 20) * u) % (h + 20) - 10
                x = (p["x"] + 30 * math.sin(2 * math.pi * p["m"] * u + p["ph"])) % w
                r = 1 + 1.5 * p["s"]
                d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 250, 235, int(60 + 60 * p["s"])))
        if self.kind in ("snow", "dust"):
            layer = layer.filter(ImageFilter.GaussianBlur(0.6))
        return layer


def render_loop(image_path: Path, out: Path, *, animation: str, on_progress=None) -> Path:
    w, h, fps, secs = settings.video_width, settings.video_height, settings.loop_fps, settings.loop_seconds
    if animation == "none":
        secs = 4
    frames = fps * secs
    base = cover(Image.open(image_path).convert("RGB"), int(w * 1.04), int(h * 1.04))
    vign = _vignette(w, h)
    parts = Particles(animation, w, h, secs)

    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
        "-c:v", settings.video_encoder, "-pix_fmt", "yuv420p",
        *(["-preset", "slow", "-crf", "23", "-tune", "film"] if settings.video_encoder == "libx264" else ["-b:v", "8M"]),
        "-g", str(fps * 2), "-movflags", "+faststart", str(out),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin
    for i in range(frames):
        u = i / frames
        # gentle "breathing" push-in, periodic over the loop
        z = 1.0 + 0.02 * (0.5 - 0.5 * math.cos(2 * math.pi * u))
        cw, ch = int(w * 1.04 / z), int(h * 1.04 / z)
        ox, oy = (base.width - cw) // 2, (base.height - ch) // 2
        frame = base.crop((ox, oy, ox + cw, oy + ch)).resize((w, h), Image.BILINEAR).convert("RGBA")
        layer = parts.draw(i / fps)
        if layer is not None:
            frame.alpha_composite(layer)
        frame.alpha_composite(vign)
        proc.stdin.write(frame.convert("RGB").tobytes())
        if on_progress and i % fps == 0:
            on_progress(i / frames)
    proc.stdin.close()
    err = proc.stderr.read().decode() if proc.stderr else ""
    if proc.wait() != 0:
        raise RuntimeError(f"loop encode failed: {err[-600:]}")
    return out
