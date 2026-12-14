"""Thumbnail editor renderer (1280×720, YouTube-ready).

A thumbnail is described by a ThumbSpec (layout, texts, font, colours, image
adjustments). The same function renders live previews and the final file, so
the editor is exactly what gets uploaded. Texts may use {title}, {length},
{mood}, {channel}, {item} placeholders, which lets a channel reuse one style.
"""

from __future__ import annotations

import io
import math
import re
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

W, H = 1280, 720  # YouTube; Shorts use SHORT_SIZE (vertical)
SHORT_SIZE = (1080, 1920)
YOUTUBE_MAX_BYTES = 2_000_000

SYS = "/System/Library/Fonts"
FONTS: dict[str, dict[str, Any]] = {
    "avenir-heavy": {"name": "Avenir Heavy", "path": f"{SYS}/Avenir Next.ttc", "index": 8},
    "futura-bold": {"name": "Futura Bold", "path": f"{SYS}/Supplemental/Futura.ttc", "index": 2},
    "futura-condensed": {"name": "Futura Condensed", "path": f"{SYS}/Supplemental/Futura.ttc", "index": 4},
    "helvetica-black": {"name": "Helvetica Condensed Black", "path": f"{SYS}/HelveticaNeue.ttc", "index": 9},
    "arial-rounded": {"name": "Rounded", "path": f"{SYS}/Supplemental/Arial Rounded Bold.ttf", "index": 0},
    "impact": {"name": "Impact", "path": f"{SYS}/Supplemental/Impact.ttf", "index": 0},
    "arial-black": {"name": "Arial Black", "path": f"{SYS}/Supplemental/Arial Black.ttf", "index": 0},
    "georgia-bold": {"name": "Georgia Bold (serif)", "path": f"{SYS}/Supplemental/Georgia Bold.ttf", "index": 0},
    "didot": {"name": "Didot (elegant)", "path": f"{SYS}/Supplemental/Didot.ttc", "index": 0},
    "helvetica-thin": {"name": "Helvetica Thin", "path": f"{SYS}/HelveticaNeue.ttc", "index": 12},
    "bradley-hand": {"name": "Handwritten", "path": f"{SYS}/Supplemental/Bradley Hand Bold.ttf", "index": 0},
    "courier-bold": {"name": "Typewriter", "path": f"{SYS}/Supplemental/Courier New Bold.ttf", "index": 0},
}
FALLBACK_FONTS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]

LAYOUTS = {
    "classic": "Title bottom-left over a soft gradient",
    "center": "Big centred title on a dimmed image",
    "band": "Title in a coloured band",
    "big-number": "Huge length (e.g. 1 HOUR) with a small title",
    "split": "Colour panel on the left, image on the right",
    "minimal": "Image first — just a small label",
    "item": "Minimal card — the item's round icon and its name (Shorts)",
}
PAPER = (248, 249, 250)

DEFAULT_SPEC: dict[str, Any] = {
    "source": None,  # {"kind": "asset", "asset_id": …} | {"kind": "frame", "t": seconds}
    "zoom": 1.0, "focus_x": 0.5, "focus_y": 0.5,
    "brightness": 1.0, "contrast": 1.05, "saturation": 1.1, "blur": 0, "vignette": 0.35,
    "layout": "classic",
    "font": "avenir-heavy",
    "headline": "{title}", "headline_size": 92, "headline_color": "#ffffff", "uppercase": False,
    "subtitle": "{length}", "subtitle_size": 46, "subtitle_color": "#ffd36b",
    "badge": "{mood}", "badge_color": "#ffffff",
    "accent": "#6c4df7",
    "stroke": 0, "shadow": True,
    "overlay_strength": 0.65,
}

_font_cache: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def font(font_id: str, size: int) -> ImageFont.FreeTypeFont:
    key = (font_id, size)
    if key not in _font_cache:
        f = FONTS.get(font_id) or FONTS["avenir-heavy"]
        try:
            _font_cache[key] = ImageFont.truetype(f["path"], size, index=f["index"])
        except OSError:
            for fb in FALLBACK_FONTS:
                if Path(fb).exists():
                    _font_cache[key] = ImageFont.truetype(fb, size)
                    break
            else:
                _font_cache[key] = ImageFont.load_default(size=size)
    return _font_cache[key]


def available_fonts() -> list[dict[str, str]]:
    return [{"id": k, "name": v["name"]} for k, v in FONTS.items() if Path(v["path"]).exists()]


_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍]+")


def clean(text: str) -> str:
    """System fonts have no emoji glyphs; drop them (and the spaces they leave)."""
    return re.sub(r"\s{2,}", " ", _EMOJI.sub("", text)).strip(" -—|·")


def fill_placeholders(text: str, ctx: dict[str, str]) -> str:
    try:
        return clean(text.format(**ctx))
    except (KeyError, IndexError, ValueError):
        return clean(text)


def _hex(c: str, alpha: int = 255) -> tuple[int, int, int, int]:
    c = (c or "#ffffff").lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    try:
        return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), alpha)
    except ValueError:
        return (255, 255, 255, alpha)


# ---------------- background ----------------
def _background(img: Image.Image, s: dict[str, Any], box=(W, H)) -> Image.Image:
    bw, bh = box
    img = img.convert("RGB")
    zoom = max(1.0, min(3.0, float(s.get("zoom", 1.0))))
    scale = max(bw / img.width, bh / img.height) * zoom
    rw, rh = math.ceil(img.width * scale), math.ceil(img.height * scale)
    img = img.resize((rw, rh), Image.LANCZOS)
    fx, fy = float(s.get("focus_x", 0.5)), float(s.get("focus_y", 0.5))
    left = int(max(0, min(rw - bw, fx * rw - bw / 2)))
    top = int(max(0, min(rh - bh, fy * rh - bh / 2)))
    img = img.crop((left, top, left + bw, top + bh))
    img = ImageEnhance.Brightness(img).enhance(float(s.get("brightness", 1)))
    img = ImageEnhance.Contrast(img).enhance(float(s.get("contrast", 1)))
    img = ImageEnhance.Color(img).enhance(float(s.get("saturation", 1)))
    if s.get("blur"):
        img = img.filter(ImageFilter.GaussianBlur(float(s["blur"])))
    return img.convert("RGBA")


def _vignette(strength: float, size=(W, H)) -> Image.Image:
    W, H = size
    small = Image.new("L", (128, 72), 0)
    px = small.load()
    for y in range(72):
        for x in range(128):
            d = math.hypot((x - 63.5) / 64, (y - 35.5) / 36) / 1.414
            px[x, y] = int(255 * min(1, max(0, (d - 0.35) / 0.65)) ** 1.5 * strength)
    a = small.resize((W, H), Image.BILINEAR)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    layer.putalpha(a)
    return layer


def _gradient(direction: str, strength: float, color=(0, 0, 0), size=(W, H)) -> Image.Image:
    W, H = size
    grad = Image.new("L", (1, 256) if direction in ("bottom", "top") else (256, 1))
    for i in range(256):
        t = i / 255
        v = int(255 * strength * max(0.0, (t - 0.25) / 0.75) ** 1.4)
        if direction in ("bottom", "top"):
            grad.putpixel((0, i if direction == "bottom" else 255 - i), v)
        else:
            grad.putpixel((255 - i if direction == "left" else i, 0), v)
    layer = Image.new("RGBA", (W, H), (*color, 255))
    layer.putalpha(grad.resize((W, H), Image.BILINEAR))
    return layer


# ---------------- text ----------------
def _wrap(text: str, f, max_w: int, max_lines: int) -> list[str] | None:
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if f.getlength(trial) <= max_w:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = w
            if f.getlength(w) > max_w:
                return None
    if cur:
        lines.append(cur)
    return lines if len(lines) <= max_lines else None


def fit_text(text: str, font_id: str, size: int, max_w: int, max_lines: int, min_size: int = 28):
    """Largest size ≤ `size` at which `text` wraps into `max_lines` within `max_w`."""
    s = size
    while s >= min_size:
        f = font(font_id, s)
        lines = _wrap(text, f, max_w, max_lines)
        if lines is not None:
            return f, lines
        s -= 4
    f = font(font_id, min_size)
    return f, (_wrap(text, f, max_w, 99) or [text])[:max_lines]


def _draw_block(canvas: Image.Image, lines: list[str], f, xy, color, *, align="left", stroke=0, shadow=True, line_gap=1.08):
    x, y = xy
    asc, desc = f.getmetrics()
    lh = int((asc + desc) * line_gap)
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    shadow_layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0)) if shadow else None
    sd = ImageDraw.Draw(shadow_layer) if shadow_layer else None
    for i, line in enumerate(lines):
        lw = f.getlength(line)
        lx = x - lw / 2 if align == "center" else x - lw if align == "right" else x
        ly = y + i * lh
        if sd:
            sd.text((lx + 3, ly + 5), line, font=f, fill=(0, 0, 0, 170))
        d.text((lx, ly), line, font=f, fill=_hex(color), stroke_width=int(stroke), stroke_fill=(0, 0, 0, 255))
    if shadow_layer:
        canvas.alpha_composite(shadow_layer.filter(ImageFilter.GaussianBlur(8)))
    canvas.alpha_composite(layer)
    return lh * len(lines)


def _block_height(lines, f, line_gap=1.08):
    asc, desc = f.getmetrics()
    return int((asc + desc) * line_gap) * len(lines)


def _pill(canvas: Image.Image, text: str, xy, f, bg, fg, pad=(22, 10), anchor="tl"):
    if not text:
        return
    d = ImageDraw.Draw(canvas)
    tw = f.getlength(text)
    asc, desc = f.getmetrics()
    w, h = int(tw + pad[0] * 2), int(asc + desc + pad[1] * 2)
    x, y = xy
    if anchor == "tr":
        x -= w
    if anchor == "br":
        x, y = x - w, y - h
    if anchor == "bl":
        y -= h
    if anchor == "tc":
        x -= w // 2
    d.rounded_rectangle([x, y, x + w, y + h], radius=h // 2, fill=_hex(bg))
    d.text((x + pad[0], y + pad[1]), text, font=f, fill=_hex(fg))


def _round(img: Image.Image, side: int) -> Image.Image:
    """The centre square of `img` as a circle `side` px wide (a round icon keeps its own transparency)."""
    img = img.convert("RGBA")
    m = min(img.width, img.height)
    img = img.crop(((img.width - m) // 2, (img.height - m) // 2, (img.width + m) // 2, (img.height + m) // 2))
    img = img.resize((side, side), Image.LANCZOS)
    mask = Image.new("L", (side * 4, side * 4), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, side * 4 - 1, side * 4 - 1], fill=255)
    mask = mask.resize((side, side), Image.LANCZOS)
    a = img.getchannel("A")
    img.putalpha(Image.composite(a, Image.new("L", a.size, 0), mask))
    return img


def _item_card(canvas: Image.Image, s: dict[str, Any], head: str, sub: str, badge: str, icon: Image.Image | None,
               base: Image.Image, margin: int, k: float = 1.0) -> Image.Image:
    """Paper (the picture shows through as "Text backdrop" goes down), a big round icon, its name under it."""
    W, H = canvas.size
    strength = float(s.get("overlay_strength", 0.65))
    canvas.alpha_composite(Image.new("RGBA", (W, H), (*PAPER, int(255 * strength))))
    fid, stroke, shadow = s["font"], s.get("stroke", 0), bool(s.get("shadow", True))
    f, lines = fit_text(head, fid, int(s["headline_size"] * k), int(W * 0.86), 2 if W > H else 3) if head else (None, [])
    fs, sub_lines = fit_text(sub, fid, int(s["subtitle_size"] * k), int(W * 0.7), 1) if sub else (None, [])
    text_h = (_block_height(lines, f) if lines else 0) + (_block_height(sub_lines, fs) + 8 if sub_lines else 0)
    gap = int(28 * k)
    side = max(220, min(int(W * 0.62), H - 2 * margin - text_h - gap))
    top = (H - (side + gap + text_h)) // 2
    ic = _round(icon if icon is not None else _background(base, s, (side, side)), side)
    shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(shade).ellipse([(W - side) // 2, top + 10, (W + side) // 2, top + side + 10], fill=(0, 0, 0, 70))
    canvas.alpha_composite(shade.filter(ImageFilter.GaussianBlur(18)))
    canvas.alpha_composite(ic, ((W - side) // 2, top))
    y = top + side + gap
    if lines:
        y += _draw_block(canvas, lines, f, (W // 2, y), s["headline_color"], align="center", stroke=stroke, shadow=shadow)
    if sub_lines:
        _draw_block(canvas, sub_lines, fs, (W // 2, y + 8), s["subtitle_color"], align="center", stroke=stroke, shadow=shadow)
    if badge:
        _pill(canvas, badge, (margin, margin), font(fid, max(26, int(int(s["subtitle_size"]) * 0.62 * k))), s["accent"], s["badge_color"])
    return canvas


# ---------------- render ----------------
def render(base: Image.Image, spec: dict[str, Any], ctx: dict[str, str], icon: Image.Image | None = None,
           size: tuple[int, int] = (W, H)) -> Image.Image:
    W, H = size
    k = min(W, H) / 720  # text and margins grow with the canvas (1.5× on a vertical Short)
    s = {**DEFAULT_SPEC, **{k: v for k, v in spec.items() if v is not None}}
    layout = s["layout"] if s["layout"] in LAYOUTS else "classic"
    head = fill_placeholders(s.get("headline") or "", ctx)
    sub = fill_placeholders(s.get("subtitle") or "", ctx)
    badge = fill_placeholders(s.get("badge") or "", ctx)
    if s.get("uppercase"):
        head, sub, badge = head.upper(), sub.upper(), badge.upper()
    fid, accent, stroke, shadow = s["font"], s["accent"], s.get("stroke", 0), bool(s.get("shadow", True))
    strength = float(s.get("overlay_strength", 0.65))
    hs, ss = int(s["headline_size"] * k), int(s["subtitle_size"] * k)
    margin = int(64 * k)

    if layout == "split":
        canvas = Image.new("RGBA", (W, H), _hex(accent))
        img = _background(base, s, (int(W * 0.58), H))
        canvas.paste(img, (W - img.width, 0))
        fade_w = 300
        ramp = Image.linear_gradient("L").rotate(-90, expand=True).resize((fade_w, H))  # 255 → 0 left to right
        edge = Image.new("RGBA", (fade_w, H), _hex(accent))
        edge.putalpha(ramp)
        canvas.alpha_composite(edge, (W - img.width, 0))
    else:
        canvas = _background(base, s, (W, H))
    if s.get("vignette"):
        canvas.alpha_composite(_vignette(float(s["vignette"]), (W, H)))

    small = font(fid, max(26, int(ss * 0.62)))

    if layout == "item":
        _item_card(canvas, s, head, sub, badge, icon, base, margin, k)

    elif layout == "classic":
        canvas.alpha_composite(_gradient("bottom", strength, size=(W, H)))
        f, lines = fit_text(head, fid, hs, int(W * 0.78), 3)
        fs, sub_lines = fit_text(sub, fid, ss, int(W * 0.7), 1) if sub else (None, [])
        total = _block_height(lines, f) + (_block_height(sub_lines, fs) + 10 if sub_lines else 0)
        y = H - margin - total
        if head:
            y += _draw_block(canvas, lines, f, (margin, y), s["headline_color"], stroke=stroke, shadow=shadow)
        if sub_lines:
            _draw_block(canvas, sub_lines, fs, (margin, y + 10), s["subtitle_color"], stroke=stroke, shadow=shadow)
        _pill(canvas, badge, (margin, margin), small, accent, s["badge_color"])

    elif layout == "center":
        dim = Image.new("RGBA", (W, H), (0, 0, 0, int(150 * strength)))
        canvas.alpha_composite(dim)
        f, lines = fit_text(head, fid, hs + 16, int(W * 0.84), 3)
        fs, sub_lines = fit_text(sub, fid, ss, int(W * 0.7), 1) if sub else (None, [])
        bh = _block_height(lines, f) + (_block_height(sub_lines, fs) + 18 if sub_lines else 0)
        top = (H - bh) // 2 + (24 if badge else 0)
        if badge:
            _pill(canvas, badge, (W // 2, top - 78), small, accent, s["badge_color"], anchor="tc")
        y = top + (_draw_block(canvas, lines, f, (W // 2, top), s["headline_color"], align="center", stroke=stroke, shadow=shadow) if head else 0)
        if sub_lines:
            _draw_block(canvas, sub_lines, fs, (W // 2, y + 18), s["subtitle_color"], align="center", stroke=stroke, shadow=shadow)

    elif layout == "band":
        f, lines = fit_text(head, fid, hs, int(W * 0.86), 2)
        band_h = _block_height(lines, f) + 70
        band = Image.new("RGBA", (W, band_h), _hex(accent, int(255 * min(1, 0.55 + strength * 0.45))))
        canvas.alpha_composite(band, (0, H - band_h))
        if head:
            _draw_block(canvas, lines, f, (margin, H - band_h + 35), s["headline_color"], stroke=stroke, shadow=False)
        if sub:
            fs, sl = fit_text(sub, fid, ss, int(W * 0.5), 1)
            _pill(canvas, sl[0], (W - margin, margin), fs, "#000000cc"[:7], s["subtitle_color"], anchor="tr")
        _pill(canvas, badge, (margin, margin), small, accent, s["badge_color"])

    elif layout == "big-number":
        canvas.alpha_composite(_gradient("left", strength, size=(W, H)))
        big, big_lines = fit_text(sub or head, fid, int(ss * 3.2), int(W * 0.55), 2, min_size=60)
        f, lines = fit_text(head if sub else "", fid, int(hs * 0.55), int(W * 0.5), 2) if sub else (None, [])
        bh = _block_height(big_lines, big, 0.95) + (_block_height(lines, f) + 16 if lines else 0)
        y = (H - bh) // 2
        y += _draw_block(canvas, big_lines, big, (margin, y), s["subtitle_color"], stroke=stroke, shadow=shadow, line_gap=0.95)
        if lines:
            _draw_block(canvas, lines, f, (margin, y + 16), s["headline_color"], stroke=stroke, shadow=shadow)
        _pill(canvas, badge, (margin, margin), small, accent, s["badge_color"])

    elif layout == "split":
        panel_w = int(W * 0.42) + 60
        f, lines = fit_text(head, fid, hs, panel_w - margin - 30, 4)
        fs, sub_lines = fit_text(sub, fid, ss, panel_w - margin - 30, 1) if sub else (None, [])
        bh = _block_height(lines, f) + (_block_height(sub_lines, fs) + 18 if sub_lines else 0)
        y = (H - bh) // 2
        if badge:
            _pill(canvas, badge, (margin, y - 76), small, "#00000055"[:7], s["badge_color"])
        y += _draw_block(canvas, lines, f, (margin, y), s["headline_color"], stroke=stroke, shadow=shadow) if head else 0
        if sub_lines:
            _draw_block(canvas, sub_lines, fs, (margin, y + 18), s["subtitle_color"], stroke=stroke, shadow=shadow)

    else:  # minimal
        label = badge or sub
        if label:
            _pill(canvas, label, (W - margin, H - margin), font(fid, max(28, int(ss * 0.8))), accent, s["badge_color"], pad=(26, 12), anchor="br")

    return canvas.convert("RGB")


def to_jpeg(img: Image.Image, max_bytes: int = YOUTUBE_MAX_BYTES) -> bytes:
    """JPEG under YouTube's 2 MB thumbnail limit."""
    for q in (92, 88, 84, 78, 70, 60):
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=q, optimize=True, progressive=True)
        if buf.tell() <= max_bytes:
            return buf.getvalue()
    return buf.getvalue()
