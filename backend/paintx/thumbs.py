"""Thumbnail styles: the item icons (posters) and the video title, 1280x720, one per language.

- fan (default): paper background, the title across the top with its last words on the yellow marker, the icons
  fanned along the bottom, an item-count badge.
- wall: every icon as a dimmed wall, the title big in white over it.
- number: ink black, a giant yellow item count over the title, the icons as a tilted column on the right.
- grid: the plain icon grid with no words (the old thumbnail).

Templates: they use the beat pictures too, and a few words a video can change ({n} = item count,
{first}/{last} = oldest/newest year). Each keeps the bottom-right corner clear for YouTube's timestamp.
- tear: one close-up filling the frame, dark vignette, a few words top-left.
- split: before / after of one item: a bright early picture, a dark blue late one, an arrow across.
- glow: deep navy, one picture glowing in the middle, short words.
- warning: a blurred picture behind a yellow-and-black warning box.
- levels: three panels from three items, warm -> blue -> dark red, "LEVEL 1 -> LEVEL n".
- vs: the real poster next to its drawing.
- comic: three drawings as comic panels under a big headline.
- spotlight: three posters, the middle one lit and framed, the others dimmed.
- timeline: oldest poster to newest poster on a red arrow, the years huge.
- curtain: a red curtain, a gold statuette and one drawing.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

STYLES = {"fan": "Poster fan", "wall": "Poster wall", "number": "Big number", "grid": "Plain grid (no words)",
          "tear": "Close-up + vignette", "split": "Before / after split", "glow": "Dark mood + glow",
          "warning": "Warning label", "levels": "3-level escalation", "vs": "Poster vs drawing",
          "comic": "3-panel comic", "spotlight": "One standout poster", "timeline": "Year timeline",
          "curtain": "Red curtain + statue", "circles": "Icon grid (round icons + names)"}
# What each template writes until a video sets its own words, per language.
WORDS = {"tear": {"en": "NOT FOR KIDS", "id": "BUKAN BUAT ANAK"},
         "split": {"en": "10 MINUTES LATER", "id": "10 MENIT KEMUDIAN"},
         "glow": {"en": "BRING TISSUES.", "id": "SIAPIN TISU."},
         "warning": {"en": "EMOTIONAL DAMAGE", "id": "SIAP-SIAP NANGIS"},
         "levels": {"en": "LEVEL 1 → LEVEL {n}", "id": "LEVEL 1 → LEVEL {n}"},
         "vs": {"en": "EXPLAINED BADLY", "id": "DIJELASIN ASAL"},
         "comic": {"en": "{n} MOVIES EXPLAINED", "id": "{n} FILM DIJELASIN"},
         "spotlight": {"en": "ONLY 1 DESERVED IT.", "id": "CUMA 1 YANG PANTES."},
         "timeline": {"en": "{first} → {last}", "id": "{first} → {last}"},
         "curtain": {"en": "WORTH THE HYPE?", "id": "BENERAN SEBAGUS ITU?"}}
FONTS = Path(__file__).parent / "fonts"
TITLE_FONT = "InterDisplay-Black.otf"
PAPER = (248, 249, 250)
INK = (27, 26, 23)
DARK = (17, 17, 17)


def rgb(c: str) -> tuple[int, int, int]:
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _font(size: int, name: str = TITLE_FONT) -> ImageFont.FreeTypeFont:
    from paintx.layout import font  # also finds the system's fonts (Comic Sans MS for round-icon channels)
    return font(name, size)


def short_title(t: str) -> str:
    """What the thumbnail says: the video title without '(Part 1)' / '(Bagian 1)'."""
    return re.sub(r"\s*\((part|bagian)\s*\d+\)\s*$", "", t.strip(), flags=re.I)


# ---- pieces ------------------------------------------------------------------------------------


def cover(img: Image.Image, w: int, h: int) -> Image.Image:
    s = max(w / img.width, h / img.height)
    img = img.resize((max(w, round(img.width * s)), max(h, round(img.height * s))), Image.LANCZOS)
    x, y = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((x, y, x + w, y + h))


def card(img: Image.Image, w: int, h: int, radius: int = 18, border: int = 8, shadow: bool = True) -> Image.Image:
    """An icon as a card: cropped to w x h, rounded corners, a white edge and a soft shadow."""
    im = cover(img, w, h).convert("RGBA")
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), radius, fill=255)
    im.putalpha(m)
    pad = 30
    out = Image.new("RGBA", (w + border * 2 + pad * 2, h + border * 2 + pad * 2), (0, 0, 0, 0))
    box = (pad, pad, pad + w + border * 2, pad + h + border * 2)
    if shadow:
        s = Image.new("L", out.size, 0)
        ImageDraw.Draw(s).rounded_rectangle((box[0] + 4, box[1] + 12, box[2] + 4, box[3] + 12), radius + border, fill=110)
        sh = Image.new("RGBA", out.size, (0, 0, 0, 0))
        sh.putalpha(s.filter(ImageFilter.GaussianBlur(14)))
        out.alpha_composite(sh)
    if border:
        ImageDraw.Draw(out).rounded_rectangle(box, radius + border, fill=(255, 255, 255, 255))
    out.alpha_composite(im, (pad + border, pad + border))
    return out


def place(canvas: Image.Image, img: Image.Image, cx: float, cy: float, angle: float = 0) -> None:
    if angle:
        img = img.rotate(angle, Image.BICUBIC, expand=True)
    canvas.alpha_composite(img, (round(cx - img.width / 2), round(cy - img.height / 2)))


def _wrap(words: list[str], f: ImageFont.FreeTypeFont, maxw: float) -> list[list[str]]:
    lines: list[list[str]] = []
    cur: list[str] = []
    for w in words:
        if cur and f.getlength(" ".join(cur + [w])) > maxw:
            lines.append(cur)
            cur = [w]
        else:
            cur.append(w)
    if cur:
        lines.append(cur)
    return lines


def _fit(text: str, box_w: float, box_h: float, max_size: int, max_lines: int, lh: float):
    words = text.split()
    for size in range(max_size, 35, -4):
        f = _font(size)
        lines = _wrap(words, f, box_w)
        if len(lines) <= max_lines and len(lines) * size * lh <= box_h and all(f.getlength(w) <= box_w for w in words):
            return f, lines, size
    f = _font(36)
    return f, _wrap(words, f, box_w), 36


def title(canvas: Image.Image, text: str, x: float, y: float, box_w: float, box_h: float, color, marker,
          mark_last: int = 2, center: bool = False, max_size: int = 140, max_lines: int = 3, lh: float = 1.02) -> None:
    """The title in capitals, as big as fits the box; its last `mark_last` words sit on the marker."""
    f, lines, size = _fit(text.upper(), box_w, box_h, max_size, max_lines, lh)
    d = ImageDraw.Draw(canvas)
    yy = y + (box_h - len(lines) * size * lh) / 2
    n = sum(len(line) for line in lines)
    i = 0
    for line in lines:
        xx = x + (box_w - f.getlength(" ".join(line))) / 2 if center else x
        for w in line:
            ww = f.getlength(w)
            marked = bool(marker) and i >= n - mark_last
            if marked:
                top = yy + size * 0.10
                d.rounded_rectangle((xx - size * 0.10, top, xx + ww + size * 0.10, top + size * 0.86), size * 0.12,
                                    fill=marker)
            d.text((xx, yy), w, font=f, fill=INK if marked else color)
            xx += ww + f.getlength(" ")
            i += 1
        yy += size * lh


def badge(canvas: Image.Image, text: str, cx: float, cy: float, r: int, fill) -> None:
    s = Image.new("RGBA", (r * 2 + 40, r * 2 + 40), (0, 0, 0, 0))
    d = ImageDraw.Draw(s)
    d.ellipse((20, 20, 20 + r * 2, 20 + r * 2), fill=fill, outline=INK, width=6)
    f = _font(int(r * (1.1 if len(text) < 3 else 0.8)))
    d.text((20 + r, 20 + r), text, font=f, fill=INK, anchor="mm")
    place(canvas, s, cx, cy, -8)


def pick_grid(n: int, aspect: float, w: int, h: int, spec: str = "auto") -> tuple[int, int]:
    if spec != "auto":
        c, r = (int(x) for x in spec.lower().split("x"))
        return c, r
    best, best_score = (1, 1), 1e9
    for c in range(1, n + 1):
        r = math.ceil(n / c)
        waste = c * r - n
        if waste >= c:  # a whole empty row
            continue
        cell = (w / c) / (h / r)
        score = abs(math.log(cell / aspect)) + 0.25 * waste
        if score < best_score:
            best, best_score = (c, r), score
    return best


def grid(canvas: Image.Image, icons: list[Image.Image], w: int, h: int, gap: int, color, spec: str = "auto",
         fill: bool = True) -> None:
    """The icons in a grid over the whole canvas. With fill, icons repeat so no cell is empty; without, a short
    last row is spread over the full width."""
    aspects = sorted(i.width / i.height for i in icons)
    c, r = pick_grid(len(icons), aspects[len(aspects) // 2], w, h, spec)
    if fill and c * r > len(icons):
        icons = (icons * (c * r // len(icons) + 1))[: c * r]
    ImageDraw.Draw(canvas).rectangle((0, 0, w, h), fill=color)
    rows = [icons[i:i + c] for i in range(0, len(icons), c)][:r]
    ch = (h - gap * (r + 1)) / r
    for ri, row in enumerate(rows):
        cw = (w - gap * (len(row) + 1)) / len(row)
        for ci, img in enumerate(row):
            x0, y0 = round(gap + ci * (cw + gap)), round(gap + ri * (ch + gap))
            x1, y1 = round(gap + ci * (cw + gap) + cw), round(gap + ri * (ch + gap) + ch)
            canvas.paste(cover(img, x1 - x0, y1 - y0), (x0, y0))


# ---- the styles --------------------------------------------------------------------------------


def fan(icons, text, n, cfg, marker):
    W, H = cfg.width, cfg.height
    c = Image.new("RGBA", (W, H), PAPER + (255,))
    ps = icons[:7]
    k = len(ps)
    z = 1.0 if k >= 5 else 1.0 + 0.12 * (5 - k)  # few icons: bigger cards, so the fan still fills the bottom
    cw, chh = round(190 * z), round(280 * z)
    step = min(150 * z, (W - 260) / max(1, k - 1)) if k > 1 else 0
    for i, p in enumerate(ps):
        t = i - (k - 1) / 2
        place(c, card(p, cw, chh), W / 2 + t * step, H * 0.78 + (z - 1) * 40 + abs(t) ** 1.6 * 14, -t * 7)
    title(c, text, 70, 30, W - 140, 300, INK, marker, center=True, max_size=110, max_lines=2)
    badge(c, str(n), W - 130, H * 0.58, 70, marker)
    return c


def wall(icons, text, n, cfg, marker):
    W, H = cfg.width, cfg.height
    c = Image.new("RGBA", (W, H), DARK + (255,))
    grid(c, icons[: cfg.max_icons], W, H, cfg.gap, rgb(cfg.gap_color), cfg.grid)
    c.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, 150)))
    title(c, text, 80, 110, W - 160, H - 220, (255, 255, 255), marker, center=True, max_size=140, max_lines=3)
    return c


def number(icons, text, n, cfg, marker):
    W, H = cfg.width, cfg.height
    c = Image.new("RGBA", (W, H), DARK + (255,))
    mos = Image.new("RGBA", (620, 1000), (0, 0, 0, 0))
    for i, p in enumerate(icons[:6]):
        ci, ri = i % 2, i // 2
        mos.alpha_composite(card(p, 250, 370, border=0, radius=14, shadow=False), (ci * 285, ri * 320 - 40 + ci * 120))
    place(c, mos, W * 0.84, H / 2, -10)
    fade = Image.new("L", (W, 1), 0)
    for x in range(W):
        fade.putpixel((x, 0), int(255 * max(0.0, min(1.0, (W * 0.64 - x) / 160))))
    shade = Image.new("RGBA", (W, H), DARK + (255,))
    shade.putalpha(fade.resize((W, H)))
    c.alpha_composite(shade)
    ImageDraw.Draw(c).text((60, 40), str(n), font=_font(330), fill=marker, anchor="lt")
    title(c, text, 70, 370, 700, 310, (255, 255, 255), marker, max_size=92, max_lines=3)
    return c


def plain_grid(icons, text, n, cfg, marker):
    c = Image.new("RGBA", (cfg.width, cfg.height), DARK + (255,))
    grid(c, icons[: cfg.max_icons], cfg.width, cfg.height, cfg.gap, rgb(cfg.gap_color), cfg.grid, fill=False)
    return c


# ---- templates (posters + beat pictures + a few words) -------------------------------------------


@dataclass
class ThumbItem:
    """What a template knows about one item: its poster, its beat pictures in order (path, prompt, paragraph),
    its year (for the timeline) and whether it is a short highlight."""
    icon: Image.Image
    pics: list[tuple[Path, str, int]] = field(default_factory=list)
    year: Optional[int] = None
    highlight: bool = False
    pick: Optional[int] = None  # its place among the films this video chose to feature (0 = the main one)
    names: dict = field(default_factory=dict)  # its name per language
    round_icon: Optional[Image.Image] = None  # the round icon with its transparency (round-icon channels)


def circles(items: list[ThumbItem], cfg, lang: str, max_items: int = 15) -> Image.Image:
    """The "Every X Explained" thumbnail: round icons with their names under them on white. The rows are
    balanced (11 -> 6 + 5, 13 -> 5 + 4 + 4) and centred, and the icons are as big as the frame allows."""
    W, H = cfg.width, cfg.height
    c = Image.new("RGBA", (W, H), (255, 255, 255, 255))
    its = items[:max_items]
    n = max(1, len(its))
    pad_x, pad_y = W * 0.025, H * 0.04
    aw, ah = W - 2 * pad_x, H - 2 * pad_y
    CW, CH = 1.08, 1.46  # a cell is the icon plus room for its name, in icon sides

    def side_for(r: int) -> float:
        cols = -(-n // r)
        return min(aw / cols / CW, ah / r / CH)

    rows = max(range(1, min(n, 4) + 1), key=lambda r: (round(side_for(r)), -r))
    cols = -(-n // rows)
    side = side_for(rows)
    # Even rows: the longer ones first (6 + 5, not 5 + 6).
    base, extra = divmod(n, rows)
    sizes = [base + (1 if i < extra else 0) for i in range(rows)]
    cw = aw / cols
    gap_y = (ah - rows * side * CH) / (rows + 1)  # leftover height spread evenly around the rows
    d = ImageDraw.Draw(c)
    cw_text = cw * 0.96

    def fits(name: str, size: int) -> bool:
        return len(_wrap(name.split(), _font(size, "Comic Sans MS Bold.ttf"), cw_text)) <= 2

    # One label size for every name, so the grid reads evenly; a name that still won't fit shrinks alone.
    size0, floor = round(side * 0.17), round(side * 0.13)
    names = [it.names.get(lang) or it.names.get("en") or "" for it in its]
    while size0 > floor and not all(fits(nm, size0) for nm in names):
        size0 -= 1
    i = 0
    for r_, count in enumerate(sizes):
        y0 = pad_y + gap_y * (r_ + 1) + r_ * side * CH
        x_start = pad_x + (aw - count * cw) / 2
        for k in range(count):
            it = its[i]
            i += 1
            x0 = x_start + k * cw
            icon = it.round_icon or it.icon.convert("RGBA")
            ic = icon.copy()
            ic.thumbnail((round(side), round(side)), Image.LANCZOS)
            c.alpha_composite(ic, (round(x0 + (cw - ic.width) / 2), round(y0 + (side - ic.height) / 2)))
            name = it.names.get(lang) or it.names.get("en") or ""
            size = size0
            while size > 10:
                f = _font(size, "Comic Sans MS Bold.ttf")
                lines = _wrap(name.split(), f, cw_text)
                if len(lines) <= 2:
                    break
                size -= 2
            ty = y0 + side + side * 0.05
            for ln in lines[:2]:
                d.text((x0 + cw / 2, ty), " ".join(ln), font=f, fill=(17, 17, 17), anchor="ma")
                ty += size * 1.05
    return c


def _open(path: Path) -> Image.Image:
    """A beat picture as RGB; a cut-out (transparent background) goes on white, as it is drawn."""
    im = Image.open(path)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        bg.alpha_composite(im)
        return bg.convert("RGB")
    return im.convert("RGB")


def _chosen(items: list[ThumbItem]) -> list[ThumbItem]:
    return sorted((i for i in items if i.pick is not None), key=lambda i: i.pick)


def _featured(items: list[ThumbItem]) -> list[ThumbItem]:
    """The films the video chose, in its order; then short highlights (the strongest); then the rest."""
    chosen = _chosen(items)
    rest = [i for i in items if i.pick is None]
    return chosen + [i for i in rest if i.highlight] + [i for i in rest if not i.highlight]


def _pic(it: ThumbItem, prefer: tuple[str, ...] = ("close-up",), part: Optional[int] = None,
         late: bool = False) -> Image.Image:
    """One of the item's pictures: in `part` (paragraph) if given, preferring prompts that say one of `prefer`;
    without pictures, the poster."""
    pics = [p for p in it.pics if part is None or p[2] == part] or it.pics
    if not pics:
        return it.icon
    if late:
        pics = list(reversed(pics))
    for word in prefer:
        for path, prompt, _ in pics:
            if word in prompt.lower()[:160]:
                return _open(path)
    return _open(pics[len(pics) // 2][0])


def _words(style: str, words: Optional[str], lang: str, n: int, items: list[ThumbItem]) -> str:
    text = words if words else WORDS[style].get(lang) or WORDS[style]["en"]
    chosen = [i for i in _chosen(items) if i.year]
    years = sorted(i.year for i in (chosen[:2] if len(chosen) >= 2 else items) if i.year)
    return text.format(n=n, first=years[0] if years else "", last=years[-1] if years else "").strip()


def shout(canvas: Image.Image, text: str, x: float, y: float, box_w: float, box_h: float, fill=(255, 216, 77),
          stroke=INK, max_size: int = 150, max_lines: int = 2, center: bool = False, angle: float = 0) -> None:
    """Big words with a thick dark outline, as big as fit the box."""
    f, lines, size = _fit(text, box_w, box_h, max_size, max_lines, 1.0)
    sw = max(4, size // 12)
    layer = Image.new("RGBA", (round(box_w) + sw * 4, round(box_h) + sw * 4), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    yy = sw * 2 + (box_h - len(lines) * size) / 2
    for line in lines:
        t = " ".join(line)
        xx = sw * 2 + ((box_w - f.getlength(t)) / 2 if center else 0)
        d.text((xx, yy), t, font=f, fill=fill, stroke_width=sw, stroke_fill=stroke)
        yy += size
    if angle:
        place(canvas, layer, x + box_w / 2, y + box_h / 2, angle)
    else:
        canvas.alpha_composite(layer, (round(x) - sw * 2, round(y) - sw * 2))


def vignette(canvas: Image.Image, strength: int = 230) -> None:
    W, H = canvas.size
    m = Image.new("L", (W, H), strength)
    ImageDraw.Draw(m).ellipse((W * 0.08, H * 0.02, W * 0.92, H * 1.05), fill=0)
    shade = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    shade.putalpha(m.filter(ImageFilter.GaussianBlur(W // 9)))
    canvas.alpha_composite(shade)


def tint(img: Image.Image, color, amount: float, bright: float = 1.0, sat: float = 1.0) -> Image.Image:
    img = ImageEnhance.Color(img.convert("RGB")).enhance(sat)
    img = ImageEnhance.Brightness(img).enhance(bright)
    return Image.blend(img, Image.new("RGB", img.size, color), amount)


def arrow(canvas: Image.Image, x0: float, y0: float, x1: float, y1: float, width: float, color,
          outline=INK) -> None:
    """A fat arrow from (x0, y0) to (x1, y1), with a dark outline."""
    ang = math.atan2(y1 - y0, x1 - x0)
    head = width * 2.2
    bx, by = x1 - head * math.cos(ang), y1 - head * math.sin(ang)
    nx, ny = -math.sin(ang), math.cos(ang)
    w, hw = width / 2, width * 1.25
    pts = [(x0 + nx * w, y0 + ny * w), (bx + nx * w, by + ny * w), (bx + nx * hw, by + ny * hw), (x1, y1),
           (bx - nx * hw, by - ny * hw), (bx - nx * w, by - ny * w), (x0 - nx * w, y0 - ny * w)]
    d = ImageDraw.Draw(canvas)
    d.polygon(pts, fill=color, outline=outline, width=max(3, int(width / 5)))


def framed(img: Image.Image, w: int, h: int, border: int = 10, color=INK) -> Image.Image:
    """A picture cropped to w x h inside a thick square frame (a comic panel)."""
    out = Image.new("RGBA", (w + border * 2, h + border * 2), color + (255,))
    out.paste(cover(img, w, h), (border, border))
    return out


def glow_behind(canvas: Image.Image, box: tuple[float, float, float, float], color, radius: int = 60,
                alpha: int = 230) -> None:
    W, H = canvas.size
    m = Image.new("L", (W, H), 0)
    ImageDraw.Draw(m).rounded_rectangle(box, 30, fill=alpha)
    g = Image.new("RGBA", (W, H), tuple(color) + (255,))
    g.putalpha(m.filter(ImageFilter.GaussianBlur(radius)))
    canvas.alpha_composite(g)


def tear(items, text, n, cfg, marker):
    W, H = cfg.width, cfg.height
    it = _featured(items)[0]
    c = cover(_pic(it, ("extreme close-up", "close-up")), W, H).convert("RGBA")
    vignette(c)
    shout(c, text, 60, 50, W * 0.52, H * 0.42, fill=marker, max_size=130)
    return c


def split(items, text, n, cfg, marker):
    W, H = cfg.width, cfg.height
    it = _featured(items)[0]
    before = cover(_pic(it, ("wide", "medium"), part=0), W // 2, H)
    after = cover(tint(_pic(it, ("close-up",), part=2, late=True), (20, 40, 90), 0.35, bright=0.7, sat=0.35), W // 2, H)
    c = Image.new("RGBA", (W, H), DARK + (255,))
    c.paste(before, (0, 0))
    c.paste(after, (W // 2, 0))
    ImageDraw.Draw(c).rectangle((W // 2 - 6, 0, W // 2 + 6, H), fill=(255, 255, 255))
    arrow(c, W * 0.30, H * 0.56, W * 0.70, H * 0.56, 46, (230, 40, 40))
    shout(c, text, 70, 36, W - 140, H * 0.30, fill=(255, 255, 255), max_size=120, center=True)
    return c


def glow(items, text, n, cfg, marker):
    W, H = cfg.width, cfg.height
    c = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    top, bottom = (14, 22, 48), (2, 3, 8)
    d = ImageDraw.Draw(c)
    for y in range(H):
        t = y / H
        d.line((0, y, W, y), fill=tuple(round(a + (b - a) * t) for a, b in zip(top, bottom)))
    it = _featured(items)[0]
    pw, ph = 560, 400
    cx, cy = W * 0.36, H * 0.52
    box = (cx - pw / 2, cy - ph / 2, cx + pw / 2, cy + ph / 2)
    glow_behind(c, box, (255, 214, 120), radius=70)
    place(c, card(_pic(it, ("close-up",)), pw, ph, radius=24, border=0, shadow=False), cx, cy)
    shout(c, text, W * 0.66, 70, W * 0.30, H * 0.46, fill=(255, 255, 255), max_size=110, max_lines=3)
    return c


def warning(items, text, n, cfg, marker):
    W, H = cfg.width, cfg.height
    it = _featured(items)[0]
    bg = cover(_pic(it, ("close-up",)), W, H).filter(ImageFilter.GaussianBlur(9))
    c = ImageEnhance.Brightness(bg).enhance(0.55).convert("RGBA")
    x0, y0, x1, y1 = 70, 150, 860, 560
    stripes = Image.new("RGBA", (x1 - x0, y1 - y0), (255, 205, 0, 255))
    sd = ImageDraw.Draw(stripes)
    for k in range(-(y1 - y0), x1 - x0, 70):
        sd.polygon([(k, 0), (k + 35, 0), (k + 35 + (y1 - y0), y1 - y0), (k + (y1 - y0), y1 - y0)], fill=INK)
    m = Image.new("L", stripes.size, 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, x1 - x0 - 1, y1 - y0 - 1), 26, fill=255)
    stripes.putalpha(m)
    c.alpha_composite(stripes, (x0, y0))
    b = 30
    d = ImageDraw.Draw(c)
    d.rounded_rectangle((x0 + b, y0 + b, x1 - b, y1 - b), 16, fill=(255, 216, 0))
    d.text((x0 + b + 30, y0 + b + 22), "⚠ WARNING", font=_font(54), fill=INK)
    title(c, text, x0 + b + 30, y0 + b + 100, x1 - x0 - 2 * b - 60, y1 - y0 - 2 * b - 120, INK, None,
          max_size=110, max_lines=2)
    return c


def levels(items, text, n, cfg, marker):
    W, H = cfg.width, cfg.height
    k = len(items)
    chosen = _chosen(items)
    picks = (chosen + [i for i in (items[0], items[k // 2], items[-1]) if i not in chosen])[:3] if k >= 3 \
        else (items * 3)[:3]
    looks = [((255, 170, 80), 0.18, 1.08, 1.1), ((40, 90, 200), 0.32, 0.85, 0.6), ((150, 10, 20), 0.30, 0.72, 0.55)]
    c = Image.new("RGBA", (W, H), DARK + (255,))
    pw = W // 3
    for i, (it, (col, amt, br, sa)) in enumerate(zip(picks, looks)):
        img = tint(_pic(it, ("close-up", "medium close-up")), col, amt, bright=br, sat=sa)
        c.paste(cover(img, pw - 6, H), (i * pw + 3, 0))
    band = Image.new("RGBA", (W, 170), (0, 0, 0, 0))
    bd = ImageDraw.Draw(band)
    for y in range(170):
        bd.line((0, y, W, y), fill=(0, 0, 0, int(220 * (1 - y / 170) ** 0.7)))
    c.alpha_composite(band)
    shout(c, text, 60, 24, W - 120, 120, fill=marker, max_size=100, max_lines=1, center=True)
    nums = ["1", "2", "3"] if chosen else ["1", str(k // 2 + 1) if k >= 3 else "2", str(k)]
    for i, label in enumerate(nums):
        if i < 2:  # the third badge would sit in the timestamp corner
            badge(c, label, i * pw + pw / 2, H * 0.80, 52, marker)
    return c


def vs(items, text, n, cfg, marker):
    W, H = cfg.width, cfg.height
    it = _featured(items)[0]
    c = Image.new("RGBA", (W, H), (255, 255, 255, 255))
    c.paste(cover(it.icon, W // 2, H), (0, 0))
    c.paste(cover(_pic(it, ("medium", "wide")), W // 2, H), (W // 2, 0))
    ImageDraw.Draw(c).rectangle((W // 2 - 6, 0, W // 2 + 6, H), fill=INK)
    badge(c, "VS", W / 2, H * 0.50, 64, marker)
    shout(c, text, W * 0.54, 40, W * 0.42, H * 0.34, fill=marker, max_size=96, angle=-4)
    return c


def comic(items, text, n, cfg, marker):
    W, H = cfg.width, cfg.height
    c = Image.new("RGBA", (W, H), (255, 214, 64, 255))
    d = ImageDraw.Draw(c)
    for y in range(0, H, 26):  # halftone dots
        for x in range((y // 26 % 2) * 13, W, 26):
            d.ellipse((x - 3, y - 3, x + 3, y + 3), fill=(240, 190, 40))
    shout(c, text, 50, 22, W - 100, 160, fill=(255, 255, 255), max_size=110, max_lines=1, center=True)
    picks = (_featured(items) * 3)[:3]
    pw, ph = 360, 420
    for i, (it, ang) in enumerate(zip(picks, (3, -2, 2.5))):
        place(c, framed(_pic(it, ("medium", "close-up")), pw, ph, 12), 60 + pw / 2 + i * (pw + 28) + 10,
              200 + ph / 2 + (20 if i == 1 else 0) - (40 if i == 2 else 0), ang)
    return c


def spotlight(items, text, n, cfg, marker):
    W, H = cfg.width, cfg.height
    c = Image.new("RGBA", (W, H), (20, 20, 24, 255))
    picks = (_featured(items) * 3)[:3]
    side = [ImageEnhance.Brightness(p.icon).enhance(0.4) for p in (picks[1], picks[2])]
    sw, sh = 250, 370
    mw, mh = 300, 444
    cy = H * 0.60
    place(c, card(side[0], sw, sh, border=0, shadow=True), W * 0.22, cy + 20)
    place(c, card(side[1], sw, sh, border=0, shadow=True), W * 0.74, cy + 20)
    box = (W * 0.48 - mw / 2, cy - mh / 2, W * 0.48 + mw / 2, cy + mh / 2)
    glow_behind(c, (box[0] - 10, box[1] - 10, box[2] + 10, box[3] + 10), marker, radius=40, alpha=255)
    d = ImageDraw.Draw(c)
    d.rounded_rectangle((box[0] - 12, box[1] - 12, box[2] + 12, box[3] + 12), 22, fill=marker)
    place(c, card(picks[0].icon, mw, mh, border=0, shadow=False, radius=14), W * 0.48, cy)
    shout(c, text, 50, 28, W * 0.62, 130, fill=(255, 255, 255), max_size=90, max_lines=1)
    arrow(c, W * 0.70, 95, W * 0.56, H * 0.30, 26, marker)
    return c


def timeline(items, text, n, cfg, marker):
    W, H = cfg.width, cfg.height
    c = Image.new("RGBA", (W, H), (44, 46, 52, 255))
    chosen = [i for i in _chosen(items) if i.year]
    pool = chosen[:2] if len(chosen) >= 2 else items
    dated = sorted((i for i in pool if i.year), key=lambda i: i.year) or items
    if len(chosen) >= 2:  # the small circles: the other films between the two chosen years
        dated = [dated[0]] + [i for i in sorted((i for i in items if i.year), key=lambda i: i.year)
                              if dated[0].year <= i.year <= dated[-1].year and i not in dated] + [dated[-1]]
    old, new = dated[0], dated[-1]
    shout(c, text, 60, 20, W - 120, 190, fill=(255, 255, 255), max_size=170, max_lines=1, center=True)
    pw, ph = 240, 350
    place(c, card(old.icon, pw, ph), W * 0.14, H * 0.60, 4)
    place(c, card(new.icon, pw, ph), W * 0.66, H * 0.56, -4)
    arrow(c, W * 0.25, H * 0.88, W * 0.80, H * 0.88, 34, (225, 40, 40))
    mids = [i for i in dated[1:-1]][:3]
    for k, it in enumerate(mids):
        x = W * (0.29 + 0.085 * k)
        dot = card(_pic(it, ("close-up", "medium")), 96, 96, radius=48, border=5, shadow=False)
        place(c, dot, x, H * 0.70)
    return c


def statuette(h: int) -> Image.Image:
    """A simple gold award statue (an original drawing, not a trademark)."""
    w = int(h * 0.42)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    gold, dark = (232, 186, 70), (150, 105, 20)
    d.rounded_rectangle((w * 0.12, h * 0.86, w * 0.88, h * 0.99), 8, fill=dark)
    d.rounded_rectangle((w * 0.22, h * 0.79, w * 0.78, h * 0.87), 6, fill=gold)
    d.rounded_rectangle((w * 0.36, h * 0.18, w * 0.64, h * 0.80), w * 0.14, fill=gold)  # body
    d.ellipse((w * 0.37, h * 0.04, w * 0.63, h * 0.19), fill=gold)  # head
    d.rounded_rectangle((w * 0.28, h * 0.30, w * 0.72, h * 0.37), 8, fill=gold)  # arms crossed
    d.line((w * 0.50, h * 0.40, w * 0.50, h * 0.78), fill=dark, width=max(2, w // 40))
    d.rounded_rectangle((w * 0.40, h * 0.22, w * 0.46, h * 0.75), 6, fill=(255, 230, 150))  # shine
    return im


def curtain(items, text, n, cfg, marker):
    W, H = cfg.width, cfg.height
    c = Image.new("RGBA", (W, H), (90, 0, 10, 255))
    d = ImageDraw.Draw(c)
    for x in range(W):  # folds
        v = 0.55 + 0.45 * (0.5 + 0.5 * math.sin(x / 38.0))
        d.line((x, 0, x, H), fill=(int(150 * v), int(10 * v), int(22 * v)))
    vignette(c, 170)
    st = statuette(560)
    glow_behind(c, (W * 0.06, 120, W * 0.06 + st.width, 120 + st.height), (255, 210, 120), radius=50, alpha=150)
    c.alpha_composite(st, (int(W * 0.06), 120))
    it = _featured(items)[0]
    place(c, card(_pic(it, ("close-up", "medium")), 400, 400, radius=30, border=10), W * 0.46, H * 0.56, -3)
    shout(c, text, W * 0.66, 70, W * 0.31, H * 0.50, fill=marker, max_size=110, max_lines=3)
    return c


DRAW = {"fan": fan, "wall": wall, "number": number, "grid": plain_grid}
TEMPLATES = {"tear": tear, "split": split, "glow": glow, "warning": warning, "levels": levels, "vs": vs,
             "comic": comic, "spotlight": spotlight, "timeline": timeline, "curtain": curtain}


def make(style: str, icons: list[Image.Image], text: str, n: int, cfg, marker: str,
         items: Optional[list[ThumbItem]] = None, words: Optional[str] = None, lang: str = "en") -> Image.Image:
    """One thumbnail as an RGB image. Templates use `items` (posters + beat pictures) and `words`
    (the video's own, else the template's default in `lang`)."""
    if style == "circles":
        return circles(items or [ThumbItem(icon=i) for i in icons], cfg, lang).convert("RGB")
    if style in TEMPLATES:
        its = items or [ThumbItem(icon=i) for i in icons]
        return TEMPLATES[style](its, _words(style, words, lang, n, its), n, cfg, rgb(marker)).convert("RGB")
    return DRAW.get(style, fan)(icons, short_title(text), n, cfg, rgb(marker)).convert("RGB")
