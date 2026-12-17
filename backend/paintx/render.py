"""Render the 16:9 video, the 9:16 shorts and the grid thumbnail.

1. The timeline comes from the voice's word times (timing.py), with a title card opening every item.
2. The video is a list of shots: an item's title card, then one shot per beat (its picture, camera move,
   on-screen keyword and captions).
3. Every frame is drawn with Pillow (in parallel; a frame equal to the one before is reused) and piped
   to ffmpeg as raw pixels, then muxed with the mixed and mastered audio.
"""

from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from PIL import Image, ImageDraw

from paintx import layout as L
from paintx import media, sfx, thumbs
from paintx.config import Channel, channel_dir
from paintx.icons import icon_path, item_visual
from paintx.schema import GROUP_PAGE, LANG_NAMES, Project, blocks, extra_key, find_block, find_segment, picture_keys
from paintx.store import ProjectStore, grid_intro, now, status
from paintx.timing import Chunk, Piece, TWord, Timeline, add_cards, build, chunks, time_words
from paintx.words import load_words

Progress = Callable[[float, str], None]
AUTO_CAMERA = ("zoom_in", "pan_right", "zoom_out", "pan_left")


class RenderError(Exception):
    pass


@dataclass
class Shot:
    start: float
    end: float
    kind: str  # "card" (an item's title card) | "beat"
    block: str
    seg: Optional[str] = None  # the beat's key
    camera: str = "none"
    overlay: Optional[str] = None  # on-screen keyword
    pop: bool = True  # pops in at its start
    sfx: Optional[Path] = None
    chunks: list[Chunk] = field(default_factory=list)
    grid: bool = False  # an intro beat: shows the grid of every item's picture
    zoom: bool = False  # a title card that starts on the grid and zooms into its item
    more: list[tuple[str, float]] = field(default_factory=list)  # (extra picture key, when it comes in)


@dataclass
class Clip:
    path: Path
    at: float
    start: float = 0.0
    end: Optional[float] = None
    gain_db: float = 0.0


# ---- timeline and shots ---------------------------------------------------------------------------


def timeline(st: ProjectStore, p: Project, ch: Channel, lang: str, cards: bool = True) -> Timeline:
    a = p.voices.get(lang)
    if not a or not st.path(a.file).exists():
        raise RenderError(f"make the {LANG_NAMES[lang]} voice first")
    words = load_words(st.path(a.words))
    tl = build(p.manifest, words, a.duration, ch.voice, ch.render.end_hold_s, lang)
    if cards:  # the long video's timeline, also what the app shows
        lengths = {bid: TITLE_DELAY_S + _spoken_end(st, a) + ch.render.title_gap_s
                   for bid, a in _titles(st, p, ch, lang).items()}
        if ch.render.transition == "gridpan" and not p.grouped:  # grouped: no fly-over, cards keep their own length
            r = ch.render
            for n, b in enumerate(b for b in blocks(p.manifest) if b.item):
                least = (r.grid_hold_s + r.card_zoom_s if n == 0 else r.pan_s) + 0.35
                lengths[b.id] = max(lengths.get(b.id, r.card_s), least)
        tl = add_cards(tl, ch.render.card_s, lengths)
        out = st.dir / "out"
        out.mkdir(exist_ok=True)
        (out / f"timing-{lang}.json").write_text(json.dumps(tl.to_json(), ensure_ascii=False, indent=1),
                                                encoding="utf-8")
    return tl


TITLE_DELAY_S = 0.35  # the spoken name starts this long after its title card comes in


def _titles(st: ProjectStore, p: Project, ch: Channel, lang: str) -> dict:
    """The items' spoken names that are made (item id -> AudioState)."""
    if not ch.render.say_titles:
        return {}
    return {bid: a for bid, a in p.titles.get(lang, {}).items() if st.path(a.file).is_file()}


def _spoken_end(st: ProjectStore, a) -> float:
    """When the last word of a short clip ends (its file has some silence after it)."""
    try:
        ws = load_words(st.path(a.words))
        return ws[-1].end if ws else a.duration
    except (OSError, ValueError):
        return a.duration


def _beat_sfx(p: Project, key: str, ch: Channel) -> Optional[Path]:
    """The beat's own sound; else the default sound at the first beat of each paragraph."""
    _, i, beat = find_segment(p.manifest, key)
    if beat.sfx is not None:
        return sfx.resolve(beat.sfx)
    first_of_paragraph = key.endswith("b1")
    return sfx.resolve(ch.default_sfx) if first_of_paragraph else None


def _camera(beat_camera: str, n: int) -> str:
    return AUTO_CAMERA[n % len(AUTO_CAMERA)] if beat_camera == "auto" else beat_camera


def _beat_shots(p: Project, tb, ch: Channel, lang: str, counter: list[int], d: float = 0.0,
                grid: bool = False) -> list[Shot]:
    out = []
    for i, s in enumerate(tb.segments):
        _, _, beat = find_segment(p.manifest, s.key)
        cs = chunks(s.words, ch.captions.max_words, ch.captions.max_chars)
        out.append(Shot(s.start + d, s.end + d, "beat", tb.id, s.key, "none" if grid else _camera(beat.camera, counter[0]),
                        beat.overlay(lang), not (grid and i), _beat_sfx(p, s.key, ch), _shift(cs, d) if d else cs,
                        grid=grid, more=[] if grid else _more_times(beat, s, lang, d)))
        counter[0] += 1
    return out


def _more_times(beat, s, lang: str, d: float) -> list[tuple[str, float]]:
    """When each extra picture of a beat comes in: on its `at` word (English: that word's own time; other
    languages: the same share of the line), else the line shared out evenly. Never in its last 0.4 s."""
    out = []
    dur = max(1e-3, s.end - s.start)
    for j in range(len(beat.more)):
        idx, frac = beat.at_fraction(j)
        t = s.start + frac * dur
        if lang == "en" and idx is not None and idx < len(s.words):
            t = s.words[idx].start
        t = min(max(t, s.start + 0.2), s.end - 0.4)
        out.append((extra_key(s.key, j), round(t + d, 3)))
    return out


def long_shots(p: Project, tl: Timeline, ch: Channel, lang: str) -> list[Shot]:
    out: list[Shot] = []
    counter = [0]
    grid = grid_intro(p.manifest, ch)
    for b in tl.blocks:
        if b.card:
            out.append(Shot(b.card[0], b.card[1], "card", b.id, sfx=sfx.resolve(ch.card_sfx),
                            zoom=grid and ch.render.card_zoom_s > 0))
        out += _beat_shots(p, b, ch, lang, counter, grid=grid and b.kind == "intro")
    return out


def grid_times(shots: list[Shot], n: int) -> list[float]:
    """When each item's picture pops into the intro grid: one after another over the first part of the intro."""
    intro = [s for s in shots if s.grid]
    if not intro or not n:
        return []
    t0, t1 = intro[0].start, intro[-1].end
    step = min(0.45, 0.65 * (t1 - t0) / n)
    return [round(t0 + 0.2 + i * step, 3) for i in range(n)]


def _shift(cs: list[Chunk], d: float) -> list[Chunk]:
    return [Chunk([TWord(w.text, w.start + d, w.end + d, w.matched) for w in c.words], c.start + d, c.end + d)
            for c in cs]


def short_plan(st: ProjectStore, p: Project, tl: Timeline, bid: str, ch: Channel, lang: str):
    """(shots, audio clips, total seconds) of one item's short: its title card (with the hook line spoken over it,
    if there is one), then its beats. `tl` is the timeline without cards."""
    tb = tl.block(bid)
    i = [b.id for b in tl.blocks].index(bid)
    prev = tl.blocks[i - 1] if i > 0 else None
    nxt = tl.blocks[i + 1] if i + 1 < len(tl.blocks) else None
    s0 = max(tb.speech_start - ch.voice.lead_s, prev.speech_end if prev else 0.0)
    s1 = tb.speech_end + ch.shorts.tail_s
    s1 = min(s1, nxt.speech_start - 0.05) if nxt else min(s1, p.voices[lang].duration)
    item = find_block(p.manifest, bid).item
    voice = st.path(p.voices[lang].file)
    audio: list[Clip] = []
    shots: list[Shot] = []
    H = ch.render.card_s
    card_chunks: list[Chunk] = []
    hook = p.hooks.get(lang, {}).get(bid)
    text = item.hook(lang)
    if text and hook and st.path(hook.file).exists():
        hw = load_words(st.path(hook.words))
        tw = time_words([t for t in text.split() if t.strip()], hw, hook.duration)
        H = max(H, hook.duration + ch.shorts.hook_gap_s)
        audio.append(Clip(st.path(hook.file), 0.0))
        card_chunks = chunks(tw, ch.captions.max_words, ch.captions.max_chars)
    shots.append(Shot(0.0, H, "card", bid, sfx=sfx.resolve(ch.card_sfx), chunks=card_chunks))
    off = H - s0
    audio.append(Clip(voice, H, s0, s1))
    beats = _beat_shots(p, tb, ch, lang, [0], off)
    beats[0].start = H
    shots += beats
    total = H + (s1 - s0) + ch.shorts.end_hold_s
    shots[-1].end = total
    return shots, audio, total


# ---- frames ------------------------------------------------------------------------------------


PAN_SPEED = 140  # pixels a second at most, for the pan of a cover picture
MORE_SLIDE_S = 0.35  # how long the pictures already in take to make room for a new one


def pop_scale(k: int, ch: Channel) -> float:
    n = ch.render.pop_frames
    if k < 0 or k >= n or n <= 1:
        return 1.0 if k >= 0 else 0.0
    p = (k + 1) / n
    a, o = ch.render.pop_from, ch.render.pop_overshoot
    if p <= 0.6:
        q = p / 0.6
        v = a + (o - a) * (1 - (1 - q) ** 2)
    else:
        q = (p - 0.6) / 0.4
        v = o + (1 - o) * q
    return round(v, 3)


def _ease(u: float) -> float:
    u = min(1.0, max(0.0, u))
    return 0.5 - 0.5 * math.cos(math.pi * u)


def camera_at(cam: str, u: float, t_in: float, ch: Channel, w: int) -> tuple[float, float, float]:
    """(scale, dx, dy) of a picture `u` (0..1) through its shot, `t_in` seconds after it started."""
    z, pan = ch.render.zoom, ch.render.pan * w
    e = _ease(u)
    if cam == "zoom_in":
        return 1.0 + z * e, 0.0, 0.0
    if cam == "zoom_out":
        return 1.0 + z * (1 - e), 0.0, 0.0
    if cam == "pan_left":
        return 1.0 + z / 2, pan * (0.5 - e), 0.0
    if cam == "pan_right":
        return 1.0 + z / 2, pan * (e - 0.5), 0.0
    if cam == "shake" and t_in < ch.render.shake_s:
        k = 1 - t_in / ch.render.shake_s
        a = ch.render.shake_px * (w / 1920) * k
        return 1.03, a * math.sin(t_in * 95), a * math.cos(t_in * 77)
    if cam == "shake":
        return 1.03, 0.0, 0.0
    return 1.0, 0.0, 0.0


class Painter:
    """Draws frames for one video: the pictures, icons and texts are prepared once and reused."""

    def __init__(self, st: ProjectStore, p: Project, ch: Channel, lay: L.Layout, allow_missing: bool, lang: str,
                 grid_at: Optional[list[float]] = None):
        self.caps = lay.h > lay.w or getattr(ch.captions, "long_enabled", True)  # 16:9 captions can be off
        self.st, self.p, self.ch, self.lay, self.lang = st, p, ch, lay, lang
        self.bg = L.rgb(p.bg(ch.default_bg))
        self.icons: dict[str, L.Visual] = {}  # what stands for each item: its icon, its first picture, or its name
        self.visual_kind: dict[str, str] = {}  # "icon" | "scene" | "text"
        self.pics: dict[str, Optional[Path]] = {}
        self.items: list[str] = []  # item ids in order (the grid's cells)
        self.grid_at = grid_at or []
        grid = grid_intro(p.manifest, ch)
        missing = []
        for b in blocks(p.manifest):
            if b.item:
                self.items.append(b.id)
                f, kind = item_visual(st, p, b.id)
                self.visual_kind[b.id] = kind
                if kind == "icon":
                    self.icons[b.id] = f
                    if not f:
                        missing.append(f"icon {b.id}")
                elif kind == "scene":  # no icon: its own first picture, cut to fit where the icon would be
                    img = Image.open(f).convert("RGBA")
                    self.icons[b.id] = L.disc(img) if ch.layout.icon_shape == "circle" else L.trim(img)
                else:  # no icon, no picture yet: its name
                    self.icons[b.id] = L.name_tile(b.item.label(lang), ch.layout, round_=ch.layout.icon_shape == "circle")
            for bk, beat in zip(b.keys(), b.segments):
                for k, _ in picture_keys(bk, beat):
                    slot = p.images.get(k)
                    v = slot.current() if slot else None
                    path = st.path(v.cut or v.file) if v else None
                    self.pics[k] = path if path and path.is_file() else None
                    if not self.pics[k] and k == bk and not (grid and b.kind == "intro"):
                        missing.append(f"picture {k}")  # a missing extra is just left out
        if missing and not allow_missing:
            raise RenderError("missing: " + ", ".join(missing[:8]) + (" …" if len(missing) > 8 else ""))
        self._cache: dict[tuple, Image.Image] = {}
        self.base = Image.new("RGBA", (lay.w, lay.h), (*self.bg, 255))
        self.pic_zoom = 1 + ch.render.zoom + 0.03  # pictures are prepared this much larger, for the camera
        # painted full-frame pictures in a tall video (the shorts): they fill a window the full width of the frame
        # (cropped to it) and pan slowly across, instead of sitting small in the middle
        self.cover = bool(p.manifest.full_frame) and lay.h > lay.w
        self.cover_h = round(min(lay.w * 0.95, lay.caption_y - lay.caption_size * 1.4 - (lay.pic[1] - lay.pic[3] / 2) + 60))
        pcx, pcy, mw, mh = lay.pic
        self.grid_size = (round(mw * self.pic_zoom), round(mh * self.pic_zoom))
        # the grid always sits under the keyword's place, so it does not jump when a keyword comes and goes
        top, bottom = min(pcy - mh / 2, lay.overlay[1] + lay.overlay_size * 0.7), pcy + mh / 2
        if lay.overlay[1] < pcy:  # keyword above the picture: keep the grid under it
            top = max(top, lay.overlay[1] + lay.overlay_size * 0.7)
        else:  # keyword below the picture (e.g. at the bottom): keep the grid above it
            top = pcy - mh / 2
            bottom = min(bottom, lay.overlay[1] - lay.overlay_size * 0.7)
        if bottom - top < mh * 0.3:  # never let the grid collapse (or go negative): use the picture's own space
            top, bottom = pcy - mh / 2, pcy + mh / 2
        self.grid_k = (bottom - top) / mh
        self.grid_center = (pcx, (top + bottom) / 2)
        gw, gh = self.grid_size
        # Grouped: the intro grid shows the first page only (151 tiny cells would be unreadable)
        self.overview = self.items[:GROUP_PAGE[p.group_style]] if p.grouped else self.items
        cells = L.grid_cells(len(self.overview), gw, gh, gap=max(6, round(min(gw, gh) * 0.035)))
        # cells no bigger than ~70% of a title card's picture, so zooming into one is always a zoom in
        s0 = self.grid_k / self.pic_zoom
        if cells:
            side = cells[0][2] - cells[0][0]
            cap = 0.72 * lay.card[2] / s0
            if side > cap:
                f = cap / side
                cells = [(round(gw / 2 + (x0 - gw / 2) * f), round(gh / 2 + (y0 - gh / 2) * f),
                          round(gw / 2 + (x0 - gw / 2) * f) + round(cap), round(gh / 2 + (y0 - gh / 2) * f) + round(cap))
                         for x0, y0, _, _ in cells]
        self.cells = cells

    def _piece(self, key: tuple, make):
        if key not in self._cache:
            self._cache[key] = make()
        return self._cache[key]

    def picture(self, key: str) -> Image.Image:
        """The beat's picture fitted to the stage with room to zoom in (prepared once)."""
        _, _, mw, mh = self.lay.pic

        def make():
            path = self.pics.get(key)
            if not path:
                return L.placeholder(round(mh * 1.2), mh)
            img = Image.open(path).convert("RGBA")
            if self.cover:  # as tall as the window (with room for the camera); wider than it, for the pan
                h = round(self.cover_h * self.pic_zoom)
                w = max(round(img.width * h / img.height), round(self.lay.w * self.pic_zoom))
                return img.resize((w, round(img.height * w / img.width)), Image.LANCZOS)
            return L.fit(L.trim(img), round(mw * self.pic_zoom), round(mh * self.pic_zoom))
        return self._piece(("pic", key), make)

    def _icon(self, bid: str, box: int) -> Image.Image:
        lc = self.ch.layout
        b = find_block(self.p.manifest, bid)
        return self._piece(("icon", bid, box), lambda: L.icon_card(
            self.icons.get(bid), box, round(lc.icon_radius * box / 590), max(2, round(lc.icon_outline * box / 590)),
            b.item.label(self.lang)))

    @property
    def circles(self) -> bool:
        return self.ch.layout.icon_shape == "circle"

    @property
    def gridpan(self) -> bool:
        return self.ch.render.transition == "gridpan" and self.lay.w > self.lay.h

    @property
    def grouped(self) -> bool:
        """Items come in pages (a grid or a list) with the current one lit, instead of a zoom (16:9 only)."""
        return self.p.grouped and self.lay.w > self.lay.h

    @property
    def header(self) -> bool:
        return self.ch.layout.header and self.lay.w > self.lay.h

    def _round(self, bid: str, box: int, label: bool) -> Image.Image:
        b = find_block(self.p.manifest, bid)
        return self._piece(("round", bid, box, label), lambda: L.circle_cell(
            self.icons.get(bid), box, b.item.label(self.lang), self.ch.layout, label))

    def cell(self, i: int) -> Image.Image:
        x0, y0, x1, y1 = self.cells[i]
        if self.circles:
            return self._round(self.items[i], x1 - x0, self.ch.layout.grid_labels)
        return self._icon(self.items[i], x1 - x0)

    def pan_grid(self) -> tuple[Image.Image, list[tuple[float, float]], int, list[Image.Image]]:
        """The grid the camera flies over between items: big round icons with names, `grid_cols` to a row.
        Returns the image, each item's centre on it, and the cell size."""
        def make():
            k = self.lay.w / 1920
            side = round(430 * k)
            cols = max(1, min(self.ch.render.grid_cols, len(self.items)))
            rows = max(1, math.ceil(len(self.items) / cols))
            m = side // 2
            size = (cols * side + 2 * m, rows * side + 2 * m)
            img = Image.new("RGBA", size, (0, 0, 0, 0))
            row_imgs = [Image.new("RGBA", size, (0, 0, 0, 0)) for _ in range(rows)]  # each row alone
            centres = []
            for i, bid in enumerate(self.items):
                r, c = divmod(i, cols)
                in_row = min(cols, len(self.items) - r * cols)
                x = m + (cols - in_row) * side / 2 + c * side
                y = m + r * side
                cellimg = self._round(bid, side, True) if self.circles else self._icon(bid, round(side * 0.8))
                at = (round(x + (side - cellimg.width) / 2), round(y + (side - cellimg.height) / 2))
                img.alpha_composite(cellimg, at)
                row_imgs[r].alpha_composite(cellimg, at)
                centres.append((x + side / 2, y + side / 2))
            return img, centres, side, row_imgs
        return self._piece(("pangrid",), make)

    def grid(self, shown: int, last_pop: float, dim_before: int = -1, focus: int = -1, fade: float = 0.0) -> Image.Image:
        """Every item's picture in a grid; the first `shown` are in (the last one popping), those before
        `dim_before` faded; with a `focus`, all others fade out by `fade` (0..1)."""
        def make():
            img = Image.new("RGBA", self.grid_size, (0, 0, 0, 0))
            for i in range(min(shown, len(self.cells))):
                c = self.cell(i)
                a = (0.35 if i < dim_before else 1.0) * ((1 - fade) if focus >= 0 and i != focus else 1.0)
                if a < 0.999:
                    c = c.copy()
                    c.putalpha(c.getchannel("A").point(lambda v, a=a: v * a))
                x0, y0, x1, y1 = self.cells[i]
                sc = last_pop if i == shown - 1 else 1.0
                L.place(img, c, (x0 + x1) // 2, (y0 + y1) // 2, sc)
            return img
        if focus >= 0:  # frames of a zoom are each different: not kept
            return make()
        return self._piece(("grid", shown, last_pop, dim_before), make)

    def card_icon(self, bid: str) -> Image.Image:
        if self.circles:
            return self._round(bid, self.lay.card[2], False)
        return self._icon(bid, self.lay.card[2])

    def head(self, bid: str) -> tuple[Image.Image, Image.Image]:
        """The item's name for the top of the frame, and its small round icon for the top right."""
        k = self.lay.w / 1920
        b = find_block(self.p.manifest, bid)
        lc = self.ch.layout
        name = self._piece(("headname", bid), lambda: L.text_img(
            b.item.label(self.lang), lc.header_font, round(lc.header_size * k), "#111111", round(1300 * k),
            min_size=round(30 * k), max_lines=1))
        icon = self._round(bid, round(124 * k), False) if self.circles else self._icon(bid, round(110 * k))
        return name, icon

    def card_label(self, bid: str) -> Image.Image:
        b = find_block(self.p.manifest, bid)
        lc = self.ch.layout
        return self._piece(("label", bid), lambda: L.card_label(
            b.number if lc.card_number else None, b.item.label(self.lang), lc, self.lay.label_size,
            round(self.lay.w * 0.85)))

    def mini(self, bid: str) -> Image.Image:
        """The item's poster and name, kept in the top-left corner during its beats (the long video)."""
        k = self.lay.w / 1920

        def make():
            b = next(b for b in blocks(self.p.manifest) if b.id == bid)
            return L.mini_title(self.icons.get(bid), b.item.label(self.lang), round(96 * k))
        return self._piece(("mini", bid), make)

    def show_mini(self, bid: str) -> bool:
        return self.ch.render.mini_title and self.lay.w > self.lay.h and bid in self.items

    def chrome(self, canvas: Image.Image, bid: str, ov, ov_pop: float) -> None:
        """The mini title, then the keyword: moved right if it would run into the mini title."""
        k = self.lay.w / 1920
        right = 0
        if self.header and bid in self.items:
            name, icon = self.head(bid)
            L.place(canvas, name, self.lay.w // 2, round(78 * k))
            L.place(canvas, icon, round(self.lay.w - 96 * k), round(82 * k))
            if ov and ov_pop > 0:
                L.place(canvas, self.overlay(ov), self.lay.overlay[0], self.lay.overlay[1], ov_pop)
            return
        if self.show_mini(bid):
            m = self.mini(bid)
            x, y = round(40 * k), round(28 * k)
            canvas.alpha_composite(m, (x, y))
            right = x + m.width + round(24 * k)
        if ov and ov_pop > 0:
            ox, oy, _ = self.lay.overlay
            o = self.overlay(ov)
            if right and oy - o.height / 2 < round(28 * k) + self.mini(bid).height:
                ox = max(ox, right + o.width / 2)
            L.place(canvas, o, round(ox), oy, ov_pop)

    def _clear_of_keyword(self, pcy: float, mh: float) -> tuple[float, float]:
        """(centre y, scale) that keep the picture out of the keyword's place: under it when the keyword is at the
        top, above it when the keyword is at the bottom (the Paint look). Never smaller than 30% of the picture."""
        lay = self.lay
        top, bottom = pcy - mh / 2, pcy + mh / 2
        oy, half = lay.overlay[1], lay.overlay_size * 0.7
        if oy < pcy:  # keyword above
            top = max(top, oy + half)
        else:  # keyword below
            bottom = min(bottom, oy - half)
        if bottom - top < mh * 0.3:
            return pcy, 1.0
        return (top + bottom) / 2, (bottom - top) / mh

    def overlay(self, text: str) -> Image.Image:
        return self._piece(("ov", text), lambda: L.overlay_img(text, self.ch.layout, self.lay.overlay_size,
                                                               self.lay.overlay[2]))

    def caption(self, words: tuple, active: int) -> Image.Image:
        return self._piece(("cap", words, active), lambda: L.caption_img(list(words), active, self.ch.captions,
                                                                          self.lay.caption_size, self.lay.caption_w))

    def spec(self, sh: Shot, f: int, fps: int) -> tuple:
        """Everything that decides how frame `f` looks (equal specs = equal frames)."""
        t = f / fps
        t_in = t - sh.start
        k = f - round(sh.start * fps)
        pop = pop_scale(k, self.ch) if sh.pop else 1.0
        dur = max(1e-3, sh.end - sh.start)
        extra: tuple = ()
        kind = sh.kind
        if sh.kind == "card" and self.grouped and sh.block in self.items:
            # the page this item is on, then the item lights up (a short ease, so few distinct frames)
            e = _ease(min(1.0, t_in / 0.35))
            return ("page", sh.block, None, 1.0, 0.0, 0.0, None, 0.0, None, -1, (self.items.index(sh.block), round(e, 2)))
        if sh.kind == "card" and self.gridpan and sh.block in self.items:
            r = self.ch.render
            i = self.items.index(sh.block)
            if i == 0:  # the whole grid, then a zoom into the first item
                e = 0.0 if t_in < r.grid_hold_s else _ease(min(1.0, (t_in - r.grid_hold_s) / max(1e-3, r.card_zoom_s)))
            else:  # from the item just explained to this one
                e = _ease(min(1.0, t_in / max(1e-3, r.pan_s)))
            return ("gridpan", sh.block, None, 1.0, 0.0, 0.0, None, 0.0, None, -1, (i, round(e, 3)))
        if sh.kind == "card":
            zs = min(self.ch.render.card_zoom_s, dur * 0.6) if sh.zoom and sh.block in self.items else 0.0
            if t_in < zs:
                kind, scale, dx, dy = "cardzoom", 1.0, 0.0, 0.0
                extra = (round(_ease(t_in / zs), 3),)
                pop = 1.0
            else:
                grow = 1.0 + 0.04 * _ease((t_in - zs) / max(1e-3, dur - zs))
                if zs:
                    scale, dx, dy = grow, 0.0, 0.0
                    extra = (pop_scale(k - round(zs * fps), self.ch),)
                else:
                    scale, dx, dy = pop * grow, 0.0, 0.0
                    extra = (pop,)
                    pop = 1.0
        else:
            scale, dx, dy = camera_at(sh.camera, t_in / dur, t_in, self.ch, self.lay.w)
            if self.cover and not sh.grid and not sh.more:
                dx, dy = self.pan(sh.seg, t_in / dur, dur, scale), 0.0
            if sh.grid:
                shown = sum(1 for g in self.grid_at if g <= t + 1e-6)
                last = pop_scale(f - round(self.grid_at[shown - 1] * fps), self.ch) if shown else 1.0
                extra = (shown, last)
            else:
                ins = [(k, at) for k, at in sh.more if self.pics.get(k) and at <= t + 1e-6]
                if ins:
                    k_new = f - round(ins[-1][1] * fps)
                    slide = round(_ease(k_new / max(1, round(MORE_SLIDE_S * fps))), 3)
                    extra = ("more", (sh.seg,) + tuple(k for k, _ in ins), slide, pop_scale(k_new, self.ch))
        ov_pop = pop_scale(k - 3, self.ch) if sh.overlay else 0.0
        cap, active = None, -1
        for c in sh.chunks:
            if c.start - 1e-6 <= t < c.end:
                cap = tuple(w.text for w in c.words)
                for i, w in enumerate(c.words):
                    if w.start <= t + 0.02:
                        active = i
                break
        return (kind, sh.block, sh.seg, round(pop * scale, 4), round(dx, 1), round(dy, 1), sh.overlay,
                ov_pop, cap, active, extra)

    def pan(self, seg: str, u: float, dur: float, scale: float) -> float:
        """Horizontal offset of a cover picture: it drifts across most of its hidden width over the beat, one way or
        the other by beat, never faster than PAN_SPEED pixels a second."""
        pic = self.picture(seg)
        spare = max(0.0, pic.width * scale / self.pic_zoom - self.lay.w) / 2
        a = min(spare * 0.85, PAN_SPEED * dur / 2)
        way = 1 if sum(map(ord, seg)) % 2 else -1
        return way * a * (1 - 2 * _ease(min(1.0, max(0.0, u))))

    def more_cells(self, n: int, cx: float, cy: float, k: float) -> list[tuple[float, float, float, float]]:
        """(centre x, centre y, width, height) of n pictures sharing the stage: side by side, or stacked when the
        stage is taller than wide (the shorts)."""
        _, _, mw, mh = self.lay.pic
        w, h = mw, mh * k
        across = w >= h
        gap = 0.04 * (w if across else h)
        if across:
            cw = (w - gap * (n - 1)) / n
            return [(cx - w / 2 + cw / 2 + i * (cw + gap), cy, cw, h) for i in range(n)]
        ch_ = (h - gap * (n - 1)) / n
        return [(cx, cy - h / 2 + ch_ / 2 + i * (ch_ + gap), w, ch_) for i in range(n)]

    def more(self, canvas: Image.Image, keys: tuple, slide: float, pop: float, cx: float, cy: float, k: float,
             scale: float, dx: float, dy: float) -> None:
        """A beat with more than one picture: those already in slide from n-1 to n places while the newest pops
        into the last one; the camera moves them all together."""
        n = len(keys)
        before, after = self.more_cells(n - 1, cx, cy, k), self.more_cells(n, cx, cy, k)
        for i, key in enumerate(keys):
            if i < n - 1:
                (ax, ay, aw, ah), (bx, by, bw, bh) = before[i], after[i]
                x, y = ax + (bx - ax) * slide, ay + (by - ay) * slide
                w, h, grow = aw + (bw - aw) * slide, ah + (bh - ah) * slide, 1.0
            else:
                x, y, w, h = after[i]
                grow = pop
            if grow <= 0:
                continue
            pic = self.picture(key)
            fit = min(w / (pic.width / self.pic_zoom), h / (pic.height / self.pic_zoom))
            px = cx + (x - cx) * scale + dx
            py = cy + (y - cy) * scale + dy
            L.place(canvas, pic, round(px), round(py), scale * fit * grow / self.pic_zoom)

    def _place_cropped(self, canvas: Image.Image, img: Image.Image, ox: float, oy: float, s: float) -> None:
        """Paste `img` scaled by `s` with its top-left at (ox, oy), resizing only the part on the canvas."""
        W, H = canvas.size
        u0, v0 = max(0.0, -ox / s), max(0.0, -oy / s)
        u1, v1 = min(img.width, (W - ox) / s), min(img.height, (H - oy) / s)
        if u1 - u0 < 1 or v1 - v0 < 1:
            return
        box = (int(u0), int(v0), math.ceil(u1), math.ceil(v1))
        part = img.crop(box)
        size = (max(1, round((box[2] - box[0]) * s)), max(1, round((box[3] - box[1]) * s)))
        part = part.resize(size, Image.BILINEAR)
        canvas.alpha_composite(part, (round(ox + box[0] * s), round(oy + box[1] * s)))

    # ---- grouped layout: pages of items, the current one lit
    def page_of(self, i: int) -> tuple[int, list[str]]:
        n = GROUP_PAGE[self.p.group_style]
        start = (i // n) * n
        return start, self.items[start:start + n]

    def page_cells(self, count: int) -> tuple[list[tuple[float, float, float, float]], float]:
        """Where each item of a page sits: (x0, y0, x1, y1) boxes, and the scale k (1 at 1920 wide)."""
        lay, k = self.lay, self.lay.w / 1920
        top, bottom, side = round(170 * k), lay.h - round(60 * k), round(70 * k)
        if self.p.group_style == "list":  # two columns of rows, filled top to bottom
            per_col = math.ceil(GROUP_PAGE["list"] / 2)
            rh = (bottom - top) / per_col
            cw = (lay.w - 3 * side) / 2
            return [(side + (j // per_col) * (cw + side), top + (j % per_col) * rh,
                     side + (j // per_col) * (cw + side) + cw, top + (j % per_col + 1) * rh) for j in range(count)], k
        cols = 4 if count > 6 else max(1, min(3, count))
        rows = max(1, math.ceil(count / cols))
        cw, rh = (lay.w - 2 * side) / cols, (bottom - top) / rows
        out = []
        for j in range(count):
            r, c = divmod(j, cols)
            in_row = min(cols, count - r * cols)
            x0 = side + (cols - in_row) * cw / 2 + c * cw
            out.append((x0, top + r * rh, x0 + cw, top + (r + 1) * rh))
        return out, k

    def page_name_size(self, ids: tuple[str, ...], fname: str, start: int, max_w: int, floor: int) -> int:
        """One name size for a whole page (the largest at which every name fits on one line), so it reads evenly."""
        def make():
            names = [find_block(self.p.manifest, b).item.label(self.lang) for b in ids]
            size = start
            while size > floor and any(L.font(fname, size).getlength(n) > max_w for n in names):
                size -= 2
            return size
        return self._piece(("pagesize", ids, fname, start, max_w), make)

    def page_item(self, bid: str, box: tuple[float, float, float, float], k: float) -> Image.Image:
        """One item on a page: picture and name in a grid cell, or number, picture and name in a list row."""
        x0, y0, x1, y1 = box
        w, h = round(x1 - x0), round(y1 - y0)
        b = find_block(self.p.manifest, bid)
        lc = self.ch.layout
        _, ids = self.page_of(self.items.index(bid))
        ids = tuple(ids)

        def make():
            img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            if self.p.group_style == "list":
                pad = round(h * 0.12)
                d = ImageDraw.Draw(img)
                f = L.font(lc.title_font, round(h * 0.36))
                d.text((pad, h // 2), f"#{b.number}", font=f, fill=lc.label_color, anchor="lm")
                x = pad + round(f.getlength(f"#{len(self.items)}")) + pad
                if self.visual_kind[bid] != "text":
                    pic = L.circle_cell(self.icons[bid], h - 2 * pad, "", lc, False) if self.circles else \
                        L.icon_card(self.icons[bid], h - 2 * pad, round(h * 0.1), max(2, round(h * 0.03)))
                    img.alpha_composite(pic, (x, (h - pic.height) // 2))
                    x += pic.width + pad
                any_pic = any(self.visual_kind[i] != "text" for i in ids)
                text_x = pad + round(f.getlength(f"#{len(self.items)}")) + pad + (h - pad if any_pic else 0)
                size = self.page_name_size(ids, lc.title_font, round(h * 0.4), w - text_x - pad, max(10, round(h * 0.2)))
                t = L.text_img(b.item.label(self.lang), lc.title_font, size, lc.label_color, w - x - pad,
                               min_size=max(10, round(h * 0.2)), max_lines=1)
                img.alpha_composite(t, (x, (h - t.height) // 2))
                return img
            side = round(min(w * 0.82, h * 0.72))
            src = self.icons[bid]
            if self.visual_kind[bid] == "text":  # no picture: its number in the tile, its name under it
                src = L.name_tile(f"#{b.number}", lc, round_=self.circles)
            pic = L.circle_cell(src, side, "", lc, False) if self.circles else \
                L.icon_card(src, side, round(lc.icon_radius * side / 590), max(2, round(lc.icon_outline * side / 590)))
            img.alpha_composite(pic, ((w - pic.width) // 2, round(h * 0.03)))
            size = self.page_name_size(ids, lc.label_font, round(48 * k), round(w * 0.94), max(10, round(22 * k)))
            t = L.text_img(b.item.label(self.lang), lc.label_font, size, lc.label_color, round(w * 0.94),
                           min_size=max(10, round(22 * k)), max_lines=1)
            img.alpha_composite(t, ((w - t.width) // 2, min(h - t.height, round(h * 0.03) + pic.height + round(8 * k))))
            return img
        return self._piece(("pageitem", bid, w, h), make)

    def page_base(self, start: int, ids: tuple[str, ...]) -> Image.Image:
        """The page with every item faded and its range at the top ("#13-24 of 151")."""
        def make():
            img = Image.new("RGBA", (self.lay.w, self.lay.h), (0, 0, 0, 0))
            cells, k = self.page_cells(len(ids))
            for bid, box in zip(ids, cells):
                it = self.page_item(bid, box, k).copy()
                it.putalpha(it.getchannel("A").point(lambda v: int(v * 0.32)))
                img.alpha_composite(it, (round(box[0]), round(box[1])))
            lc = self.ch.layout
            rng = f"#{start + 1}–{start + len(ids)} of {len(self.items)}"
            t = L.text_img(rng, lc.header_font, round(54 * k), lc.label_color, round(self.lay.w * 0.8), max_lines=1)
            img.alpha_composite(t, ((self.lay.w - t.width) // 2, round(70 * k)))
            return img
        return self._piece(("pagebase", start, ids), make)

    def page(self, canvas: Image.Image, i: int, e: float) -> None:
        start, ids = self.page_of(i)
        canvas.alpha_composite(self.page_base(start, tuple(ids)))
        cells, k = self.page_cells(len(ids))
        box = cells[i - start]
        bid = self.items[i]
        x0, y0, x1, y1 = box
        lit = self.page_item(bid, box, k)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        canvas.paste((*self.bg, 255), (round(x0), round(y0), round(x1), round(y1)))  # hide its faded copy
        grow = 1.0 + (0.04 if self.p.group_style == "list" else 0.08) * e
        if self.p.group_style == "list":  # a highlight bar behind the row, a little wider than it
            pad = round(lit.height * 0.12)
            bar = Image.new("RGBA", (lit.width + 2 * pad, lit.height), (0, 0, 0, 0))
            ImageDraw.Draw(bar).rounded_rectangle((0, round(lit.height * 0.08), bar.width - 1, round(lit.height * 0.92)),
                                                  radius=round(lit.height * 0.2), fill=L.rgb(self.ch.layout.overlay_color) + (255,))
            L.place(canvas, bar, round(cx), round(cy), grow * (0.92 + 0.08 * e))
        L.place(canvas, lit, round(cx), round(cy), grow)

    def compose(self, spec: tuple) -> bytes:
        kind, bid, seg, scale, dx, dy, ov, ov_pop, cap, active, extra = spec
        lay = self.lay
        canvas = self.base.copy()
        cx, cy, box = lay.card
        if kind == "page":
            self.page(canvas, *extra)
            return canvas.convert("RGB").tobytes()
        if kind == "gridpan":
            i, e = extra
            g, centres, side, row_imgs = self.pan_grid()
            cols = max(1, min(self.ch.render.grid_cols, len(self.items)))
            if i > 0 or e > 0:  # close up, only the rows the camera is on: the others fade (first item) or are gone
                keep = {i // cols, (i - 1) // cols if i else 0}

                def rows_only(fade: float, size=g.size):
                    out_ = Image.new("RGBA", size, (0, 0, 0, 0))
                    for r, ri in enumerate(row_imgs):
                        if r in keep:
                            out_.alpha_composite(ri)
                        elif fade < 1:
                            faded = ri.copy()
                            faded.putalpha(faded.getchannel("A").point(lambda v, a=1 - fade: int(v * a)))
                            out_.alpha_composite(faded)
                    return out_
                g = rows_only(e) if i == 0 and e < 1 else self._piece(("rows", tuple(sorted(keep))), lambda: rows_only(1.0))
            s1 = lay.h / (side * 1.75)  # close: one row, about three icons across, like the reference
            if i == 0:  # the grid as wide as the frame, from its top row (rows below may run off the bottom)
                s0 = min(lay.w * 0.96 / g.width, s1)
                a = (g.width / 2, min(g.height / 2, lay.h / 2 / s0))
                s = s0 * (s1 / s0) ** e
            else:
                a = centres[i - 1]
                s = s1
            b = centres[i]
            gx, gy = a[0] + (b[0] - a[0]) * e, a[1] + (b[1] - a[1]) * e
            self._place_cropped(canvas, g, lay.w / 2 - gx * s, lay.h / 2 - gy * s, s)
            return canvas.convert("RGB").tobytes()
        if kind == "cardzoom":
            # the grid, zooming from where it sits in the intro into this item's cell, which lands on the card
            e = extra[0]
            i = self.items.index(bid)
            g = self.grid(len(self.items), 1.0, dim_before=i, focus=i, fade=min(1.0, e * 1.6))
            x0, y0, x1, y1 = self.cells[i]
            ux, uy = (x0 + x1) / 2, (y0 + y1) / 2
            gcx, gcy = self.grid_center
            s0 = self.grid_k / self.pic_zoom
            s1 = box / (x1 - x0)
            s = s0 * (s1 / s0) ** e
            p0x, p0y = gcx + (ux - g.width / 2) * s0, gcy + (uy - g.height / 2) * s0
            px, py = p0x + (cx - p0x) * e, p0y + (cy - p0y) * e
            self._place_cropped(canvas, g, px - ux * s, py - uy * s, s)
            # Keep the item's mini-title visible while its poster zooms out of
            # the intro grid. Otherwise the first card has no label until the
            # zoom ends, unlike every later title card.
            lab = self.card_label(bid)
            L.place(canvas, lab, cx, round(lay.card_label_y + lab.height / 2), max(0.01, e))
        elif kind == "card":
            L.place(canvas, self.card_icon(bid), cx, cy, scale)
            label_pop = extra[0] if extra else 1.0
            if label_pop > 0:
                lab = self.card_label(bid)
                L.place(canvas, lab, cx, round(lay.card_label_y + lab.height / 2), label_pop)
        else:
            pcx, pcy, _, mh = lay.pic
            k = 1.0
            if extra and extra[0] == "more":
                if ov:  # keep the pictures clear of the keyword
                    pcy, k = self._clear_of_keyword(pcy, mh)
                self.more(canvas, extra[1], extra[2], extra[3], pcx, pcy, k, scale, dx, dy)
                self.chrome(canvas, bid, ov, ov_pop)
                if cap and self.caps:
                    L.place(canvas, self.caption(cap, active), lay.w // 2, lay.caption_y)
                return canvas.convert("RGB").tobytes()
            if extra:  # an intro beat: the grid of every item, always in the same place
                pic = self.grid(*extra)
                k = self.grid_k
                pcx, pcy = self.grid_center
            else:
                pic = self.picture(seg)
            if self.cover and not extra:  # fills the window, cropped to it; the keyword sits over it
                H = self.cover_h
                top = round(pcy - mh / 2 - (H - mh) / 2)
                win = Image.new("RGBA", (lay.w, H), (*self.bg, 255))
                s_ = scale / self.pic_zoom
                self._place_cropped(win, pic, lay.w / 2 + dx - pic.width * s_ / 2, H / 2 + dy - pic.height * s_ / 2, s_)
                canvas.alpha_composite(win, (0, top))
                if ov and ov_pop > 0:
                    ox, oy, _ = lay.overlay
                    L.place(canvas, self.overlay(ov), ox, oy, ov_pop)
                if cap and self.caps:
                    L.place(canvas, self.caption(cap, active), lay.w // 2, lay.caption_y)
                return canvas.convert("RGB").tobytes()
            if ov and not extra:  # keep the picture clear of the keyword: shrink it into the space left
                pcy, k = self._clear_of_keyword(pcy, mh)
            L.place(canvas, pic, round(pcx + dx), round(pcy + dy), scale * k / self.pic_zoom)
            self.chrome(canvas, bid, ov, ov_pop)
        if cap and self.caps:
            L.place(canvas, self.caption(cap, active), lay.w // 2, lay.caption_y)
        return canvas.convert("RGB").tobytes()


def frame_specs(painter: Painter, shots: list[Shot], total: float, fps: int) -> list[tuple]:
    n_total = max(1, round(total * fps))
    out = []
    si = 0
    for f in range(n_total):
        while si + 1 < len(shots) and f >= round(shots[si + 1].start * fps):
            si += 1
        out.append(painter.spec(shots[si], f, fps))
    return out


def encode_frames(painter: Painter, specs: list[tuple], audio: Path, total: float, dst: Path, ch: Channel,
                  draft: bool, progress: Progress) -> None:
    """Draw the frames (in parallel, in order) and pipe them into ffmpeg with the audio."""
    fps, lay = ch.render.fps, painter.lay
    tmp = dst.with_suffix(".part.mp4")
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{lay.w}x{lay.h}",
           "-r", str(fps), "-i", "-", "-i", str(audio), "-map", "0:v", "-map", "1:a", "-c:v", "libx264",
           "-preset", "ultrafast" if draft else ch.render.preset, "-tune", "animation",
           "-crf", str(ch.render.draft_crf if draft else ch.render.crf), "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.3f}", "-movflags", "+faststart", str(tmp)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    # runs of equal specs are drawn once
    runs: list[tuple[tuple, int]] = []
    for sp in specs:
        if runs and runs[-1][0] == sp:
            runs[-1] = (sp, runs[-1][1] + 1)
        else:
            runs.append((sp, 1))
    done = 0
    try:
        with ThreadPoolExecutor(max_workers=max(1, ch.render.workers)) as ex:
            batch = max(8, ch.render.workers * 4)
            for i in range(0, len(runs), batch):
                part = runs[i:i + batch]
                for (sp, n), data in zip(part, ex.map(lambda r: painter.compose(r[0]), part)):
                    for _ in range(n):
                        proc.stdin.write(data)
                    done += n
                progress(done / len(specs), f"frames {done}/{len(specs)}")
        proc.stdin.close()
    except BrokenPipeError:
        pass
    err = proc.stderr.read().decode(errors="replace")
    if proc.wait():
        raise media.MediaError("ffmpeg failed:\n" + "\n".join(err.strip().splitlines()[-12:]))
    os.replace(tmp, dst)


# ---- audio -------------------------------------------------------------------------------------

FMT = "aformat=sample_rates=48000:channel_layouts=stereo"


def mix(clips: list[Clip], music: Optional[Path], total: float, ch: Channel, dst: Path) -> None:
    args: list[str] = ["ffmpeg", "-y", "-v", "error"]
    parts, labels = [], []
    for i, c in enumerate(clips):
        args += ["-i", str(c.path)]
        trim = f"atrim=start={c.start:.3f}" + (f":end={c.end:.3f}" if c.end is not None else "")
        parts.append(f"[{i}:a]{FMT},{trim},asetpts=PTS-STARTPTS,volume={c.gain_db:.2f}dB,"
                     f"adelay={round(c.at * 1000)}:all=1[a{i}]")
        labels.append(f"[a{i}]")
    if music:
        n = len(clips)
        args += ["-stream_loop", "-1", "-i", str(music)]
        fade = min(ch.mix.music_fade_s, total / 3)
        parts.append(f"[{n}:a]{FMT},atrim=0:{total:.3f},volume={ch.mix.music_db:.1f}dB,"
                     f"afade=t=out:st={total - fade:.3f}:d={fade:.3f}[mus]")
        labels.append("[mus]")
    parts.append("".join(labels) + f"amix=inputs={len(labels)}:normalize=0:dropout_transition=0,"
                 f"apad=whole_dur={total:.3f},atrim=0:{total:.3f}[out]")
    args += ["-filter_complex", ";".join(parts), "-map", "[out]", "-c:a", "pcm_s16le", str(dst)]
    media.run(args)


def master(src: Path, dst: Path, ch: Channel) -> tuple[float, float]:
    """Loudness to the channel target with a true-peak limiter (gain corrected once or twice)."""
    level, peak = media.loudness(src)
    if level <= -69:
        shutil.copyfile(src, dst)
        return level, peak
    limit = 10 ** ((ch.mix.true_peak_db - 0.5) / 20)
    gain = ch.mix.lufs - level
    for _ in range(3):
        media.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-af",
                   f"volume={gain:.2f}dB,aresample=192000,alimiter=limit={limit:.4f}:attack=1:release=60:level=false,"
                   "aresample=48000", "-c:a", "pcm_s16le", str(dst)])
        level, peak = media.loudness(dst)
        if abs(level - ch.mix.lufs) <= 0.4:
            break
        gain += ch.mix.lufs - level
    return level, peak


def music_for(st: ProjectStore, p: Project, ch: Channel) -> Optional[Path]:
    if p.music and st.path(p.music).exists():
        return st.path(p.music)
    if ch.music:
        f = channel_dir() / "music" / ch.music
        if f.exists():
            return f
    return None


def _video(st: ProjectStore, p: Project, ch: Channel, lay: L.Layout, shots: list[Shot], voice_clips: list[Clip],
           total: float, name: str, draft: bool, progress: Progress, lang: str) -> Path:
    fps = ch.render.fps
    n_items = sum(1 for b in blocks(p.manifest) if b.item)
    if p.grouped:  # the intro grid shows the first page only
        n_items = min(n_items, GROUP_PAGE[p.group_style])
    painter = Painter(st, p, ch, lay, allow_missing=draft, lang=lang, grid_at=grid_times(shots, n_items))
    specs = frame_specs(painter, shots, total, fps)
    work = st.dir / ".cache" / "work"
    work.mkdir(parents=True, exist_ok=True)
    progress(0.0, f"{name}: mixing audio")
    sfx.ensure_placeholders()
    effects = [Clip(sh.sfx, max(0.0, sh.start), gain_db=ch.mix.sfx_db) for sh in shots
               if sh.sfx and (sh.pop or sh.grid)]
    raw, mastered = work / f"{name}.mix.wav", work / f"{name}.master.wav"
    mix(voice_clips + effects, music_for(st, p, ch), total, ch, raw)
    master(raw, mastered, ch)
    out = st.dir / "out" / (f"{name}-draft.mp4" if draft else f"{name}.mp4")
    out.parent.mkdir(exist_ok=True)
    encode_frames(painter, specs, mastered, total, out, ch, draft,
                  lambda f, m: progress(0.05 + 0.95 * f, f"{name}: {m}"))
    progress(1.0, f"{name}: done")
    return out


def _voice_clips(st: ProjectStore, p: Project, tl: Timeline, lang: str) -> list[Clip]:
    f = st.path(p.voices[lang].file)
    return [Clip(f, pc.at, pc.src_start, pc.src_end) for pc in tl.audio
            if pc.src_end is None or pc.src_end > pc.src_start]


def render_long(st: ProjectStore, ch: Channel, lang: str = "en", draft: bool = False,
                progress: Progress = lambda f, m: None) -> Path:
    media.require_ffmpeg()
    p = st.load()
    _check(st, p, ch, draft, lang)
    tl = timeline(st, p, ch, lang)
    lay = L.long_layout(ch).scaled(ch.render.draft_scale if draft else 1.0)
    name = f"long-{lang}"
    said = _titles(st, p, ch, lang)
    titles = [Clip(st.path(said[b.id].file), b.card[0] + TITLE_DELAY_S) for b in tl.blocks if b.card and b.id in said]
    out = _video(st, p, ch, lay, long_shots(p, tl, ch, lang), _voice_clips(st, p, tl, lang) + titles, tl.duration,
                 name, draft, progress, lang)
    _record(st, name, out, draft, seconds=tl.duration, lang=lang)
    return out


def render_short(st: ProjectStore, ch: Channel, bid: str, lang: str = "en", draft: bool = False,
                 progress: Progress = lambda f, m: None) -> Path:
    media.require_ffmpeg()
    p = st.load()
    _check(st, p, ch, draft, lang)
    tl = timeline(st, p, ch, lang, cards=False)
    shots, audio, total = short_plan(st, p, tl, bid, ch, lang)
    lay = L.short_layout(ch).scaled(ch.render.draft_scale if draft else 1.0)
    name = f"short-{bid}-{lang}"
    out = _video(st, p, ch, lay, shots, audio, total, name, draft, progress, lang)
    _record(st, name, out, draft, block=bid, seconds=total, lang=lang)
    return out


def _check(st: ProjectStore, p: Project, ch: Channel, draft: bool, lang: str) -> None:
    s = status(st, p, ch)
    v = s["voices"].get(lang)
    if not v or not v["made"]:
        raise RenderError(f"make the {LANG_NAMES[lang]} voice first")
    if not draft and s["blockers"]:
        raise RenderError("; ".join(s["blockers"]) + " (a draft renders with grey placeholders)")


def _record(st: ProjectStore, key: str, out: Path, draft: bool, block: Optional[str] = None,
            seconds: Optional[float] = None, lang: Optional[str] = None) -> None:
    from paintx.schema import Output

    def ch_(p: Project) -> None:
        k = f"{key}-draft" if draft else key
        p.outputs[k] = Output(kind=key.split("-")[0], file=str(out.relative_to(st.dir)), created=now(), draft=draft,
                              block=block, seconds=round(seconds, 2) if seconds else None, lang=lang)
    st.update(ch_)


# ---- thumbnail ---------------------------------------------------------------------------------


pick_grid = thumbs.pick_grid


def thumb_items(st: ProjectStore, p: Project) -> tuple[list[Image.Image], list[thumbs.ThumbItem]]:
    """The item posters, and for the templates each item's poster, beat pictures, year and highlight."""
    import re
    items = []
    for b in blocks(p.manifest):
        if not b.item:
            continue
        ip = icon_path(st, p, b.id)
        if not ip:
            continue
        pics = []
        for i, k in enumerate(b.keys()):
            slot = p.images.get(k)
            v = slot.current() if slot else None
            f = v and st.path(v.cut or v.file)
            if f and f.is_file():
                pics.append((f, b.segments[i].image_prompt or "", b.group_of[i]))
        ic = p.icons.get(b.id)
        m = re.search(r"\b(19|20)\d{2}\b", " ".join(x or "" for x in (b.item.icon_query, ic and ic.title, ic and ic.query)))
        src = Image.open(ip)
        items.append(thumbs.ThumbItem(icon=src.convert("RGB"), pics=pics, year=int(m.group(0)) if m else None,
                                      highlight=bool(b.item.is_short_highlight),
                                      pick=p.thumb_films.index(b.id) if b.id in p.thumb_films else None,
                                      names={lg: b.item.label(lg) for lg in ("en", "id")},
                                      round_icon=src.convert("RGBA") if src.mode in ("RGBA", "LA", "P") else None))
    if not items:
        raise RenderError("no icons yet")
    return [i.icon for i in items], items


def _thumb(st: ProjectStore, p: Project, ch: Channel, style: str, lg: str, icons, items) -> Image.Image:
    return thumbs.make(style, icons, p.manifest.title(lg), len(p.manifest.items), ch.thumb,
                       ch.captions.highlight_bg or "#FFD84D", items=items,
                       words=p.thumb_words.get(f"{style}:{lg}"), lang=lg)


def thumbnail(st: ProjectStore, ch: Channel, style: Optional[str] = None) -> list[Path]:
    """One thumbnail per language (out/thumbnail-<lang>.png) in this video's style, else the channel's."""
    p = st.load()
    icons, items = thumb_items(st, p)
    style = style or p.thumb_style or ch.thumb.style
    outs = []
    for lg in p.langs():
        out = st.dir / "out" / f"thumbnail-{lg}.png"
        out.parent.mkdir(exist_ok=True)
        _thumb(st, p, ch, style, lg, icons, items).save(out, "PNG")
        _record(st, f"thumb-{lg}", out, False, lang=lg)
        outs.append(out)

    def ch_(q: Project) -> None:  # drop the old one-for-all thumbnail and those of languages no longer made
        gone = {"thumb"} | {k for k in q.outputs if k.startswith("thumb-") and k[6:] not in q.langs()}
        q.outputs = {k: v for k, v in q.outputs.items() if k not in gone}
    st.update(ch_)
    old = st.dir / "out" / "thumbnail.png"
    if old.exists():
        old.unlink()
    return outs


def thumbnail_options(st: ProjectStore, ch: Channel, only: Optional[list[str]] = None) -> dict[str, dict[str, Path]]:
    """Every thumbnail style (or `only` these) in every language (out/thumbs/<style>-<lang>.png), to pick one from;
    then the chosen style's own thumbnails (out/thumbnail-<lang>.png) are made again."""
    p = st.load()
    icons, items = thumb_items(st, p)
    d = st.dir / "out" / "thumbs"
    d.mkdir(parents=True, exist_ok=True)
    out: dict[str, dict[str, Path]] = {}
    for style in only or list(thumbs.STYLES):
        for lg in p.langs():
            f = d / f"{style}-{lg}.png"
            _thumb(st, p, ch, style, lg, icons, items).save(f, "PNG")
            out.setdefault(style, {})[lg] = f
    thumbnail(st, ch)
    return out


def render_all(st: ProjectStore, ch: Channel, draft: bool = False, progress: Progress = lambda f, m: None,
               cancelled: Callable[[], bool] = lambda: False) -> list[Path]:
    """Every language of the video: the 16:9 video and the shorts; then a thumbnail for each language."""
    p = st.load()
    s = status(st, p, ch)
    langs = [lg for lg in p.langs() if s["voices"][lg]["made"]]
    if not langs:
        raise RenderError("make the voice first")
    shorts = [b.id for b in blocks(p.manifest) if b.item and b.item.is_short_highlight] if ch.shorts.enabled else []
    jobs = [(lg, None) for lg in langs] + [(lg, bid) for lg in langs for bid in shorts]
    steps = len(jobs) + 1
    outs: list[Path] = []
    for i, (lg, bid) in enumerate(jobs):
        if cancelled():
            raise RenderError("cancelled")
        sub = lambda f, m, i=i: progress((i + f) / steps, m)  # noqa: E731
        outs.append(render_long(st, ch, lg, draft, sub) if bid is None else render_short(st, ch, bid, lg, draft, sub))
    try:
        outs.extend(thumbnail(st, ch))
    except RenderError as e:
        progress(1.0, f"thumbnail skipped: {e}")
    progress(1.0, "all formats rendered")
    return outs
