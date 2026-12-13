"""YouTube channel banner (2560×1440). Text stays inside the 1546×423 area
that every device shows; the rest is background that TVs / desktops reveal."""

from __future__ import annotations

import io
from typing import Any

from PIL import Image, ImageDraw, ImageFilter

from app.video.thumb_editor import _background, _block_height, _draw_block, _hex, _pill, fit_text, font, fill_placeholders

BW, BH = 2560, 1440
SAFE_W, SAFE_H = 1546, 423
DESKTOP_H = 423  # desktop shows the full width at this height (centred)
MAX_BYTES = 6 * 1024 * 1024

BANNER_LAYOUTS = {
    "center": "Name and tagline centred",
    "left": "Name on the left, image on the right",
    "minimal": "Image only — name in a small pill",
}

DEFAULT_BANNER: dict[str, Any] = {
    "source": None, "zoom": 1.0, "focus_x": 0.5, "focus_y": 0.5,
    "brightness": 0.95, "contrast": 1.05, "saturation": 1.1, "blur": 0,
    "layout": "center", "font": "avenir-heavy",
    "headline": "{channel}", "headline_size": 150, "headline_color": "#ffffff", "uppercase": False,
    "subtitle": "", "subtitle_size": 60, "subtitle_color": "#ffd36b",
    "accent": "#6c4df7", "overlay_strength": 0.45, "shadow": True, "stroke": 0,
}


def render_banner(base: Image.Image, spec: dict[str, Any], ctx: dict[str, str]) -> Image.Image:
    s = {**DEFAULT_BANNER, **{k: v for k, v in spec.items() if v is not None}}
    canvas = _background(base, s, (BW, BH))
    head = fill_placeholders(s.get("headline") or "", ctx)
    sub = fill_placeholders(s.get("subtitle") or "", ctx)
    if s.get("uppercase"):
        head, sub = head.upper(), sub.upper()
    sx, sy = (BW - SAFE_W) // 2, (BH - SAFE_H) // 2
    fid, strength = s["font"], float(s.get("overlay_strength", 0.45))
    stroke, shadow = int(s.get("stroke", 0)), bool(s.get("shadow", True))

    if s["layout"] == "center":
        band = Image.new("RGBA", (BW, BH), (0, 0, 0, 0))
        mask = Image.new("L", (BW, BH), 0)
        ImageDraw.Draw(mask).rectangle([0, sy - 60, BW, sy + SAFE_H + 60], fill=int(170 * strength))
        band.putalpha(mask.filter(ImageFilter.GaussianBlur(70)))
        canvas.alpha_composite(band)
        f, lines = fit_text(head, fid, int(s["headline_size"]), SAFE_W - 80, 1, min_size=60)
        fs, sl = fit_text(sub, fid, int(s["subtitle_size"]), SAFE_W - 80, 1, min_size=28) if sub else (None, [])
        bh = _block_height(lines, f) + (_block_height(sl, fs) + 14 if sl else 0)
        y = sy + (SAFE_H - bh) // 2
        if head:
            y += _draw_block(canvas, lines, f, (BW // 2, y), s["headline_color"], align="center", stroke=stroke, shadow=shadow)
        if sl:
            _draw_block(canvas, sl, fs, (BW // 2, y + 14), s["subtitle_color"], align="center", stroke=stroke, shadow=shadow)
    elif s["layout"] == "left":
        grad = Image.linear_gradient("L").rotate(-90, expand=True).resize((int(BW * 0.6), BH))
        layer = Image.new("RGBA", grad.size, _hex(s["accent"]))
        layer.putalpha(grad.point(lambda v: int(v * (0.55 + 0.45 * strength))))
        canvas.alpha_composite(layer)
        f, lines = fit_text(head, fid, int(s["headline_size"]), int(SAFE_W * 0.62), 2, min_size=60)
        fs, sl = fit_text(sub, fid, int(s["subtitle_size"]), int(SAFE_W * 0.62), 1, min_size=28) if sub else (None, [])
        bh = _block_height(lines, f) + (_block_height(sl, fs) + 14 if sl else 0)
        y = sy + (SAFE_H - bh) // 2
        if head:
            y += _draw_block(canvas, lines, f, (sx + 40, y), s["headline_color"], stroke=stroke, shadow=shadow)
        if sl:
            _draw_block(canvas, sl, fs, (sx + 40, y + 14), s["subtitle_color"], stroke=stroke, shadow=shadow)
    else:  # minimal
        if head:
            _pill(canvas, head, (sx + SAFE_W - 30, sy + SAFE_H - 30), font(fid, 54), s["accent"], s["headline_color"], pad=(30, 14), anchor="br")
    return canvas.convert("RGB")


def to_banner_jpeg(img: Image.Image) -> bytes:
    for q in (92, 88, 82, 75, 65):
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=q, optimize=True, progressive=True)
        if buf.tell() <= MAX_BYTES:
            return buf.getvalue()
    return buf.getvalue()
