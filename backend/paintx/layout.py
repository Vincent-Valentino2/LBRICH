"""Drawing frames with Pillow.

Two stages: 16:9 (1920x1080) and 9:16 (1080x1920). A frame is either an item's title card (its icon big
with its name) or a beat: the beat's picture large in the middle with its camera move, the on-screen
keyword above it and the captions below.

Homebrew's ffmpeg cannot draw text, so every frame is drawn here and piped to ffmpeg as raw pixels.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from typing import Optional, Union

from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONTS = Path(__file__).parent / "fonts"
SYSTEM_FONT_DIRS = [Path("/System/Library/Fonts/Supplemental"), Path("/System/Library/Fonts"),
                    Path("/Library/Fonts"), Path.home() / "Library/Fonts"]


@lru_cache(maxsize=64)
def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    cands = [Path(name).expanduser(), FONTS / name, *[d / name for d in SYSTEM_FONT_DIRS]]
    for c in cands:
        if c.is_file():
            return ImageFont.truetype(str(c), size)
    return ImageFont.truetype(str(FONTS / "Inter-Bold.otf"), size)


def rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def is_dark(h: str) -> bool:
    r, g, b = rgb(h)
    return 0.299 * r + 0.587 * g + 0.114 * b < 128


@dataclass(frozen=True)
class Layout:
    w: int
    h: int
    pic: tuple[int, int, int, int]  # a beat's picture: centre x, centre y, max width, max height
    overlay: tuple[int, int, int]  # the on-screen keyword: centre x, centre y, max width
    overlay_size: int
    card: tuple[int, int, int]  # title card icon: centre x, centre y, box size
    card_label_y: int  # top of the name under it
    caption_y: int  # centre of the caption block
    caption_w: int  # widest caption line
    caption_size: int
    title: tuple[int, int, int]  # the video title (when a beat has no picture yet in a draft): cx, cy, max width
    title_size: int
    label_size: int

    def scaled(self, s: float) -> "Layout":
        if s == 1:
            return self

        def t(v):
            return tuple(round(x * s) for x in v)
        return replace(self, w=round(self.w * s) // 2 * 2, h=round(self.h * s) // 2 * 2, pic=t(self.pic),
                       overlay=t(self.overlay), overlay_size=round(self.overlay_size * s), card=t(self.card),
                       card_label_y=round(self.card_label_y * s), caption_y=round(self.caption_y * s),
                       caption_w=round(self.caption_w * s), caption_size=round(self.caption_size * s),
                       title=t(self.title), title_size=round(self.title_size * s), label_size=round(self.label_size * s))


def long_layout(ch) -> Layout:
    cc = ch.captions
    size = cc.long_size or cc.size
    if ch.layout.header:  # the reference look: name at the top, a line of narration under it, the drawing below
        top = cc.long_enabled and cc.long_position == "top"
        pic = (960, 640, 1640, 760) if top else (960, 590, 1640, 860)
        return Layout(1920, 1080, pic=pic, overlay=(960, 1010, 1500), overlay_size=ch.layout.overlay_size,
                      card=(960, 440, 620), card_label_y=780, caption_y=190 if top else 990, caption_w=1500,
                      caption_size=size, title=(960, 470, 1400), title_size=ch.layout.title_size,
                      label_size=round(ch.layout.label_size * 1.3))
    # Without burned-in captions the picture gets the space they used.
    pic = (960, 540, 1640, 900) if not cc.long_enabled else (960, 520, 1500, 760)
    return Layout(1920, 1080, pic=pic, overlay=(960, 118, 1500), overlay_size=ch.layout.overlay_size,
                  card=(960, 440, 620), card_label_y=780, caption_y=975, caption_w=1640,
                  caption_size=size, title=(960, 470, 1400), title_size=ch.layout.title_size,
                  label_size=round(ch.layout.label_size * 1.3))


def short_layout(ch) -> Layout:
    return Layout(1080, 1920, pic=(540, 980, 1000, 900), overlay=(540, 430, 960),
                  overlay_size=round(ch.layout.overlay_size * 0.95), card=(540, 860, 720), card_label_y=1270,
                  caption_y=1560, caption_w=960, caption_size=ch.captions.short_size, title=(540, 900, 940),
                  title_size=ch.layout.title_size, label_size=round(ch.layout.label_size * 1.4))


# ---- pieces (cached per render) ------------------------------------------------------------------


def contain(img: Image.Image, box: int) -> Image.Image:
    s = min(box / img.width, box / img.height)
    return img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))), Image.LANCZOS)


Visual = Union[Path, Image.Image, None]  # an item's icon file, or a picture already prepared for it


def open_visual(src: Visual) -> Optional[Image.Image]:
    if isinstance(src, Image.Image):
        return src.convert("RGBA")
    if src and src.exists():
        return Image.open(src).convert("RGBA")
    return None


def square(img: Image.Image) -> Image.Image:
    """The middle square of a picture (a scene shown where an icon would be)."""
    s = min(img.width, img.height)
    x, y = (img.width - s) // 2, (img.height - s) // 2
    return img.crop((x, y, x + s, y + s))


def disc(img: Image.Image, size: int = 640, ring: str = "#111111") -> Image.Image:
    """A picture cut to a circle with a black ring, like the round icons LBRich draws."""
    sq = square(img.convert("RGBA")).resize((size, size), Image.LANCZOS)
    flat = Image.new("RGBA", (size, size), (255, 255, 255, 255))
    flat.alpha_composite(sq)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(flat, (0, 0), mask)
    w = round(size * 0.035)
    ImageDraw.Draw(out).ellipse((w // 2, w // 2, size - 1 - w // 2, size - 1 - w // 2), outline=ring, width=w)
    return out


def name_tile(name: str, lc, size: int = 640, round_: bool = False) -> Image.Image:
    """An item with no picture: its name, big, on a white tile (a disc for the round look)."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    w = max(3, round(size * 0.035))
    if round_:
        d.ellipse((w // 2, w // 2, size - 1 - w // 2, size - 1 - w // 2), fill=(255, 255, 255, 255),
                  outline=(17, 17, 17, 255), width=w)
    else:
        d.rounded_rectangle((0, 0, size - 1, size - 1), radius=round(size * 0.08), fill=(255, 255, 255, 255))
    t = text_img(name, lc.header_font if round_ else lc.title_font, round(size * 0.2), lc.label_color,
                 round(size * (0.7 if round_ else 0.86)), min_size=max(8, size // 24), max_lines=3)
    img.alpha_composite(t, ((size - t.width) // 2, (size - t.height) // 2))
    return img


def icon_card(path: Visual, box: int, radius: int, outline: int, label_for_missing: str = "") -> Image.Image:
    """The icon fitted in a box, rounded corners and a black frame. A grey card if missing."""
    src = open_visual(path)
    if src is not None:
        img = contain(src, box - 2 * outline)
    else:
        img = Image.new("RGBA", (box - 2 * outline, box - 2 * outline), (215, 218, 224, 255))
        d = ImageDraw.Draw(img)
        f = font("Inter-Bold.otf", max(12, box // 12))
        txt = label_for_missing or "no icon"
        d.multiline_text((img.width // 2, img.height // 2), wrap(txt, f, img.width - 40), font=f,
                         fill=(90, 95, 105), anchor="mm", align="center")
    w, h = img.width + 2 * outline, img.height + 2 * outline
    card = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=255)
    if outline:
        card.paste((17, 17, 17, 255), (0, 0), mask)
    inner = Image.new("L", img.size, 0)
    ImageDraw.Draw(inner).rounded_rectangle((0, 0, img.width - 1, img.height - 1),
                                            radius=max(0, radius - outline), fill=255)
    flat = Image.new("RGBA", img.size, (255, 255, 255, 255))
    flat.alpha_composite(img)
    card.paste(flat, (outline, outline), inner)
    return card


def circle_cell(path: Visual, box: int, label: str, lc, with_label: bool) -> Image.Image:
    """A round icon (already a coloured circle, made by LBRich) in a square cell, its name under it."""
    img = Image.new("RGBA", (box, box), (0, 0, 0, 0))
    d = box * (0.66 if with_label else 0.92)
    src = open_visual(path)
    if src is not None:
        ic = contain(src, round(d))
    else:
        ic = Image.new("RGBA", (round(d), round(d)), (0, 0, 0, 0))
        ImageDraw.Draw(ic).ellipse((0, 0, ic.width - 1, ic.height - 1), fill=(215, 218, 224, 255),
                                   outline=(17, 17, 17, 255), width=max(2, round(d * 0.035)))
    top = round(box * 0.04) if with_label else (box - ic.height) // 2
    img.alpha_composite(ic, ((box - ic.width) // 2, top))
    if with_label and label:
        t = text_img(label, lc.header_font, max(10, round(box * 0.105)), lc.label_color, round(box * 0.96),
                     min_size=10, max_lines=2)
        img.alpha_composite(t, ((box - t.width) // 2, min(box - t.height, top + ic.height + round(box * 0.02))))
    return img


def reaction_img(path: Optional[Path], box: int) -> Image.Image:
    if path and path.exists():
        return contain(Image.open(path).convert("RGBA"), box)
    img = Image.new("RGBA", (box, box), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((box * 0.1, box * 0.1, box * 0.9, box * 0.9), radius=box // 12, outline=(160, 165, 175, 255),
                        width=max(2, box // 120))
    d.text((box // 2, box // 2), "no picture yet", font=font("Inter-Bold.otf", max(12, box // 16)),
           fill=(150, 155, 165, 255), anchor="mm")
    return img


def wrap(text: str, f: ImageFont.FreeTypeFont, max_w: int) -> str:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if cur and f.getlength(trial) > max_w:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return "\n".join(lines)


def text_img(text: str, fname: str, size: int, color: str, max_w: int, stroke: int = 0,
             stroke_color: str = "#FFFFFF", min_size: int = 20, max_lines: int = 3) -> Image.Image:
    """Centred, wrapped text; shrinks until it fits in max_lines."""
    s = size
    while True:
        f = font(fname, s)
        body = wrap(text, f, max_w)
        if body.count("\n") < max_lines or s <= min_size:
            break
        s = max(min_size, int(s * 0.9))
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    l, t, r, b = (int(math.floor(v)) if i < 2 else int(math.ceil(v)) for i, v in enumerate(
        probe.multiline_textbbox((0, 0), body, font=f, align="center", stroke_width=stroke, spacing=s // 6)))
    img = Image.new("RGBA", (r - l + 8, b - t + 8), (0, 0, 0, 0))
    ImageDraw.Draw(img).multiline_text((4 - l, 4 - t), body, font=f, fill=color, align="center",
                                       stroke_width=stroke, stroke_fill=stroke_color, spacing=s // 6)
    return img


def caption_img(words: list[str], active: int, cc, size: int, max_w: int) -> Image.Image:
    """One caption state: the chunk's words, the spoken one on a marker (or in the highlight colour). Up to two
    lines."""
    words = [w.upper() for w in words] if cc.uppercase else words
    f = font(cc.font, size)
    marker = getattr(cc, "highlight_bg", None)
    padx = round(size * 0.16) if marker else 0  # room for the marker around a word
    space = f.getlength(" ") + cc.outline * 1.3 + padx
    lines: list[list[int]] = [[]]
    width = 0.0
    for i, w in enumerate(words):
        wl = f.getlength(w)
        if lines[-1] and width + space + wl > max_w:
            lines.append([])
            width = 0.0
        width += (space if lines[-1] else 0) + wl
        lines[-1].append(i)
    asc, desc = f.getmetrics()
    lh = asc + desc
    gap = lh * (1.12 if marker else 1.02)
    pad = cc.outline + 6 + padx
    widths = [sum(f.getlength(words[i]) for i in ln) + space * (len(ln) - 1) for ln in lines]
    W = int(max(widths) + 2 * pad)
    H = int(gap * len(lines) + 2 * pad)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    y = pad
    for ln, lw in zip(lines, widths):
        x = (W - lw) / 2
        for i in ln:
            wl = f.getlength(words[i])
            if marker and i == active:
                top = y + asc * 0.18
                d.rounded_rectangle((x - padx, top - size * 0.08, x + wl + padx, y + lh - desc * 0.35 + size * 0.06),
                                    radius=round(size * 0.18), fill=marker)
            col = cc.highlight if i == active else cc.color
            stroke = 0 if (marker and i == active) else cc.outline
            d.text((x, y), words[i], font=f, fill=col, stroke_width=stroke, stroke_fill=cc.outline_color)
            x += wl + space
        y += gap
    return img


def mini_title(poster: Visual, name: str, h: int) -> Image.Image:
    """A white rounded chip with a black outline: the item's poster, then its name. `h` is its height."""
    ink = (17, 17, 17, 255)
    pad, ol = round(h * 0.1), max(2, h // 28)
    f = font("Inter-Bold.otf", round(h * 0.34))
    ph = h - 2 * pad
    pim = None
    im = open_visual(poster)
    if im is not None:
        pw = max(1, round(im.width * ph / im.height))
        im = im.resize((pw, ph), Image.LANCZOS)
        m = Image.new("L", (pw, ph), 0)
        ImageDraw.Draw(m).rounded_rectangle((0, 0, pw - 1, ph - 1), radius=max(2, round(h * 0.07)), fill=255)
        im.putalpha(m)
        pim = im
    gap = round(h * 0.2)
    left = pad + (pim.width + gap if pim else round(h * 0.2))
    w = left + round(f.getlength(name)) + round(h * 0.32)
    chip = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(chip)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=round(h * 0.22), fill=(255, 255, 255, 245), outline=ink, width=ol)
    if pim:
        chip.alpha_composite(pim, (pad, pad))
    d.text((left, h // 2), name, font=f, fill=ink, anchor="lm")
    return chip


def card_label(number: Optional[int], name: str, lc, size: int, max_w: int) -> Image.Image:
    """An item's name under its picture, with its number on a yellow chip: [#3] Joker."""
    name_img = text_img(name, lc.title_font, size, lc.label_color, max_w - (size * 2 if number else 0), max_lines=2)
    if not number:
        return name_img
    f = font(lc.title_font, round(size * 0.9))
    txt = f"#{number}"
    l, t, r, b = f.getbbox(txt)
    px, py = round(size * 0.28), round(size * 0.16)
    cw, chh = r - l + 2 * px, b - t + 2 * py
    chip = Image.new("RGBA", (cw + 8, chh + 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(chip)
    d.rounded_rectangle((4, 4, 4 + cw, 4 + chh), radius=round(size * 0.22), fill=lc.overlay_color,
                        outline=lc.overlay_outline_color, width=max(2, size // 16))
    d.text((4 + px - l, 4 + py - t), txt, font=f, fill=lc.overlay_outline_color)
    chip = chip.rotate(lc.overlay_angle or 0, resample=Image.BICUBIC, expand=True)
    gap = round(size * 0.3)
    W, H = chip.width + gap + name_img.width, max(chip.height, name_img.height)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    img.alpha_composite(chip, (0, (H - chip.height) // 2))
    img.alpha_composite(name_img, (chip.width + gap, (H - name_img.height) // 2))
    return img


def grid_cells(n: int, w: int, h: int, gap: int) -> list[tuple[int, int, int, int]]:
    """n square-ish cells (x0, y0, x1, y1) laid out in rows inside w x h, the last row centred."""
    if n <= 0:
        return []
    best = None
    for c in range(1, n + 1):
        r = math.ceil(n / c)
        side = min((w - gap * (c - 1)) / c, (h - gap * (r - 1)) / r)
        if best is None or side > best[0]:
            best = (side, c, r)
    side, c, r = best
    side = int(side)
    total_h = r * side + (r - 1) * gap
    out = []
    for i in range(n):
        ri, ci = divmod(i, c)
        in_row = min(c, n - ri * c)
        row_w = in_row * side + (in_row - 1) * gap
        x0 = (w - row_w) // 2 + ci * (side + gap)
        y0 = (h - total_h) // 2 + ri * (side + gap)
        out.append((x0, y0, x0 + side, y0 + side))
    return out


def drop_shadow(img: Image.Image, offset: int, blur: int, opacity: float) -> Image.Image:
    a = img.getchannel("A").point(lambda v: int(v * opacity))
    sh = Image.new("RGBA", (img.width + 2 * blur + offset, img.height + 2 * blur + offset), (0, 0, 0, 0))
    black = Image.new("RGBA", img.size, (0, 0, 0, 255))
    black.putalpha(a)
    sh.alpha_composite(black, (blur + offset, blur + offset))
    sh = sh.filter(ImageFilter.GaussianBlur(blur))
    sh.alpha_composite(img, (blur, blur))
    return sh


# ---- composing a frame -----------------------------------------------------------------------------


def place(canvas: Image.Image, piece: Image.Image, cx: int, cy: int, scale: float = 1.0) -> None:
    if scale <= 0.01:
        return
    if abs(scale - 1.0) > 1e-3:
        piece = piece.resize((max(1, round(piece.width * scale)), max(1, round(piece.height * scale))),
                             Image.BILINEAR)
    canvas.alpha_composite(piece, (round(cx - piece.width / 2), round(cy - piece.height / 2)))


def overlay_img(text: str, lc, size: int, max_w: int) -> Image.Image:
    """The on-screen keyword: big, outlined, slightly tilted."""
    img = text_img(text, lc.overlay_font, size, lc.overlay_color, max_w, stroke=lc.overlay_outline * size // 112,
                   stroke_color=lc.overlay_outline_color, max_lines=2)
    if lc.overlay_angle:
        img = img.rotate(lc.overlay_angle, resample=Image.BICUBIC, expand=True)
    return img


def trim(img: Image.Image, pad: float = 0.03) -> Image.Image:
    """Cut away the empty (transparent) margin around a cut-out picture, keeping a thin pad, so every picture fills
    the stage the same way whatever margin it was drawn with."""
    a = img.getchannel("A").point(lambda v: 255 if v > 24 else 0)
    box = a.getbbox()
    if not box:
        return img
    x0, y0, x1, y1 = box
    p = round(max(x1 - x0, y1 - y0) * pad)
    return img.crop((max(0, x0 - p), max(0, y0 - p), min(img.width, x1 + p), min(img.height, y1 + p)))


def fit(img: Image.Image, w: int, h: int) -> Image.Image:
    """Scaled (up or down) to fit inside w x h."""
    s = min(w / img.width, h / img.height)
    return img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))), Image.LANCZOS)


def placeholder(w: int, h: int, text: str = "no picture yet") -> Image.Image:
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((w * 0.05, h * 0.05, w * 0.95, h * 0.95), radius=min(w, h) // 12,
                        outline=(160, 165, 175, 255), width=max(2, min(w, h) // 150))
    f = font("Inter-Bold.otf", max(12, min(w, h) // 14))
    d.multiline_text((w // 2, h // 2), wrap(text, f, int(w * 0.8)), font=f, fill=(150, 155, 165, 255),
                     anchor="mm", align="center")
    return img
