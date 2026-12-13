from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from app.video.loop import cover

FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Arial Rounded Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def _font(size: int):
    for f in FONT_CANDIDATES:
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def _wrap(draw, text: str, font, max_w: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if draw.textlength(trial, font=font) <= max_w:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines[:3]


def render_thumbnail(image_path: Path, title: str, out: Path, color: str | None = None, big: bool = False) -> Path:
    """Background image + title. `big`: a short 2–4 word title, large, in `color` (the simple lo-fi look)."""
    w, h = 1280, 720
    img = cover(Image.open(image_path).convert("RGB"), w, h).convert("RGBA")
    shade = Image.new("RGBA", (w, h))
    d = ImageDraw.Draw(shade)
    for y in range(h):  # bottom-left darkening for legibility
        d.line([(0, y), (w, y)], fill=(0, 0, 0, int(170 * max(0, (y / h) - 0.35) / 0.65)))
    img.alpha_composite(shade)
    draw = ImageDraw.Draw(img)
    # Emoji often lack glyphs in system fonts; keep the text part for the overlay.
    clean = "".join(ch for ch in title if ord(ch) < 0x2600).strip(" -—")
    size = 150 if big else 64
    font = _font(size)
    lines = _wrap(draw, clean.lower() if big else clean, font, int(w * 0.86))
    while big and len(lines) > 2 and size > 90:  # keep big titles to two lines
        size -= 12
        font = _font(size)
        lines = _wrap(draw, clean.lower(), font, int(w * 0.86))
    step = int(size * 1.15)
    y = h - 60 - len(lines) * step
    for line in lines:
        draw.text((56, y), line, font=font, fill=color or "white", stroke_width=max(3, size // 22), stroke_fill=(0, 0, 0))
        y += step
    out.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out, quality=90)
    return out
