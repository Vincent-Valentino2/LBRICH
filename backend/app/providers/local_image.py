"""Fallback image provider: a procedural scene (no AI) so pipelines run without Flow."""

from __future__ import annotations

import hashlib
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

PALETTES = {
    "study": ["#2b2d5c", "#5b4b8a", "#e8a87c"],
    "rainy": ["#1f2a3a", "#3d5a73", "#8aa6b8"],
    "sleep": ["#0b1026", "#1c2550", "#3b3f7a"],
    "cozy": ["#2d1b2e", "#6b3a3a", "#e0a96d"],
    "cafe": ["#3a2618", "#7a5230", "#d9b38c"],
    "melancholy": ["#1b1b2f", "#3a2d4f", "#7a5c8a"],
    "sunset": ["#3b1f4a", "#d0576b", "#f6b26b"],
    "midnight": ["#0d0221", "#261447", "#ff3864"],
}


def _hex(c: str) -> tuple[int, int, int]:
    c = c.lstrip("#")
    return tuple(int(c[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def generate(prompt: str, out: Path, size=(1920, 1080), palette_key: str | None = None) -> Path:
    seed = int(hashlib.sha1(prompt.encode()).hexdigest()[:8], 16)
    rnd = random.Random(seed)
    pal = [_hex(c) for c in PALETTES.get(palette_key or "", rnd.choice(list(PALETTES.values())))]
    w, h = size
    img = Image.new("RGB", size)
    px = ImageDraw.Draw(img)
    for y in range(h):  # vertical 3-stop gradient
        t = y / (h - 1)
        a, b, k = (pal[0], pal[1], t / 0.55) if t < 0.55 else (pal[1], pal[2], (t - 0.55) / 0.45)
        px.line([(0, y), (w, y)], fill=tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3)))
    # moon / sun with glow
    glow = Image.new("RGBA", size, (0, 0, 0, 0))
    g = ImageDraw.Draw(glow)
    cx, cy, r = int(w * 0.74), int(h * 0.28), int(h * 0.09)
    g.ellipse([cx - r * 2, cy - r * 2, cx + r * 2, cy + r * 2], fill=(*pal[2], 50))
    glow = glow.filter(ImageFilter.GaussianBlur(40))
    img.paste(glow, (0, 0), glow)
    px.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(245, 240, 225))
    # layered skyline
    for layer, alpha in ((0, 120), (1, 200)):
        sky = Image.new("RGBA", size, (0, 0, 0, 0))
        d = ImageDraw.Draw(sky)
        x = 0
        while x < w:
            bw = rnd.randint(60, 160)
            bh = rnd.randint(int(h * (0.15 + layer * 0.05)), int(h * (0.45 - layer * 0.1)))
            d.rectangle([x, h - bh, x + bw, h], fill=(10, 10, 20, alpha))
            if layer == 1:
                for _ in range(rnd.randint(2, 10)):
                    wx, wy = rnd.randint(x + 6, x + bw - 12), rnd.randint(h - bh + 10, h - 20)
                    d.rectangle([wx, wy, wx + 8, wy + 12], fill=(255, 210, 120, 180))
            x += bw + rnd.randint(4, 20)
        img.paste(sky, (0, 0), sky)
    img = img.filter(ImageFilter.GaussianBlur(0.6))
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, quality=92)
    return out
