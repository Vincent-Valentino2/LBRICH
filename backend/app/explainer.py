"""LBRich ⇄ explainer engine (vendored PaintExplainer, package `paintx`).

The engine keeps its own project folders and pipeline (voice → icons → pictures → render);
this module points it at LBRich's media folder and shared Flow Chrome, gives each LBRich
channel its own engine settings, runs builds as LBRich jobs and turns finished renders into
Content records (with YouTube chapters).
"""

from __future__ import annotations

import copy

import os
from pathlib import Path
from typing import Any

from app.config import settings

EXPLAINER_HOME = settings.media_dir / "explainer"
os.environ.setdefault("PAINTX_HOME", str(EXPLAINER_HOME))

import paintx.flow_images as flow_images  # noqa: E402
from paintx import config as pconfig  # noqa: E402
from paintx import pipeline, render  # noqa: E402
from paintx import store as pstore  # noqa: E402
from paintx.schema import blocks  # noqa: E402

from app.providers.flow import CDP_PORT, flow, launch_chrome  # noqa: E402

# Pictures are drawn in LBRich's shared Flow Chrome (same profile, same control port).
flow_images.PORT = CDP_PORT
flow_images.PROFILE = settings.flow_profile_dir
flow_images.STATE = EXPLAINER_HOME / "flow.json"
from app.jobs import check_cancel as _check_cancel  # noqa: E402

flow_images.STOP_CHECK = _check_cancel  # Cancel in the Job centre stops Flow drawing loops
flow_images.open_chrome = lambda url=flow_images.HOME: launch_chrome(url)


def engine_channel(channel=None) -> pconfig.Channel:
    """The engine's settings for an LBRich channel: global defaults + the channel's own overrides."""
    base = pconfig.load_channel().model_dump()
    base["images"]["engine"] = "flow"
    if channel is not None:
        base["name"] = channel.name
        ov = (channel.visual or {}).get("explainer") or {}
        # the look as it is now (so improving a look reaches every channel using it), then the channel's own choices
        _deep_merge(base, copy.deepcopy(LOOKS.get(ov.get("_look") or "", {})))
        _deep_merge(base, {k: v for k, v in ov.items() if not k.startswith("_") and k not in LOOK_KEYS})
        for lang, v in (ov.get("_voice") or {}).items():  # the channel's own narrator wins over the look's
            if isinstance(v, dict) and v.get("voice"):
                base["voice"]["voices"][lang] = {**(base["voice"]["voices"].get(lang) or {}), **v}
        mine = ov.get("images") or {}
        for k in ("style", "flow_model"):
            if mine.get(k) and (k != "style" or ov.get("_style_id") or not ov.get("_look")):
                base["images"][k] = mine[k]
    return pconfig.Channel.model_validate(base)


def _deep_merge(dst: dict, src: dict) -> None:
    for k, v in src.items():
        if isinstance(v, dict) and isinstance(dst.get(k), dict):
            _deep_merge(dst[k], v)
        else:
            dst[k] = v


def store(pid: str) -> pstore.ProjectStore:
    st = pstore.ProjectStore(pid)
    if not st.exists():
        raise FileNotFoundError(f"No explainer project {pid!r}")
    return st


def import_scripts(text: str, source: str = "") -> list[dict]:
    return pstore.import_text(text, source=source)


def project_summary(st: pstore.ProjectStore, ch: pconfig.Channel) -> dict[str, Any]:
    p = st.load()
    s = pstore.status(st, p, ch)
    m = p.manifest
    beats = sum(len(b.segments) for b in blocks(m))
    pics = sum(1 for slot in p.images.values() if slot.current())
    return {
        "id": p.id, "title": m.video_title, "title_id": m.video_title_id, "updated": p.updated,
        "items": len(m.items), "beats": beats, "pictures": pics, "langs": p.langs(), "status": s,
        "outputs": {k: o.model_dump() for k, o in p.outputs.items()},
    }


def build(st: pstore.ProjectStore, ch: pconfig.Channel, *, steps: list[str] | None, draft: bool, force: bool,
          keys: list[str] | None, progress) -> dict:
    flow.close()  # free this thread's Playwright; the engine attaches to the same Flow Chrome
    steps = [s for s in pipeline.STEPS if s in (steps or pipeline.STEPS)]
    report: dict = {}
    if ch.layout.icon_shape == "circle" and "icons" in steps:  # round icons are drawn in Flow, not searched
        steps.remove("icons")
        if "voice" in steps:  # keep the order: voice first
            report.update(pipeline.build(st, ch, steps=["voice"], force=force, progress=progress))
            steps.remove("voice")
        report["icons"] = round_icons(st, ch, force=force, progress=progress)
    if steps:
        report.update(pipeline.build(st, ch, steps=steps, draft=draft, force=force, keys=keys, progress=progress))
    return report


# ---------------------------------------------------------------- round icons (the reference format's grid)
ICON_COLORS = ["#FFD43B", "#3BE0C4", "#E64FE0", "#F03E3E", "#69DB7C", "#FF922B", "#4C6EF5", "#9775FA",
               "#F783AC", "#22B8CF", "#A9E34B", "#FAB005", "#20C997", "#845EF7", "#FF6B6B", "#74C0FC"]
ICON_PROMPT = ("A simple flat pictogram icon of {subject}. Solid black silhouette shapes only, bold and chunky like a "
               "road-sign symbol, one clear subject, no outline circle, no frame, no shadow, no text or letters. "
               "Pure white background, centered with a wide white margin.")


def round_icon(data: bytes, color: str) -> bytes:
    """A black pictogram on a white background -> the pictogram in black on a coloured disc with a black ring."""
    import io

    from PIL import Image, ImageDraw, ImageOps

    src = Image.open(io.BytesIO(data)).convert("L")
    ink = ImageOps.autocontrast(src).point(lambda v: 0 if v > 205 else (255 if v < 90 else int((205 - v) * 255 / 115)))
    box = ink.point(lambda v: 255 if v > 60 else 0).getbbox()
    if box:
        ink = ink.crop(box)
    S = 640
    ring = round(S * 0.035)
    out = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(out)
    d.ellipse((ring // 2, ring // 2, S - 1 - ring // 2, S - 1 - ring // 2), fill=color, outline="#111111", width=ring)
    g = S * 0.56
    k = min(g / ink.width, g / ink.height)
    ink = ink.resize((max(1, round(ink.width * k)), max(1, round(ink.height * k))), Image.LANCZOS)
    glyph = Image.new("RGBA", ink.size, (17, 17, 17, 255))
    glyph.putalpha(ink)
    out.alpha_composite(glyph, ((S - ink.width) // 2, (S - ink.height) // 2))
    buf = io.BytesIO()
    out.save(buf, "PNG")
    return buf.getvalue()


def round_icons(st: pstore.ProjectStore, ch: pconfig.Channel, *, force: bool = False, only: list[str] | None = None,
                progress=lambda f, m: None) -> dict[str, str]:
    """Draw each item's pictogram in Flow and make it a round icon (only those missing, unless forced)."""
    from paintx import icons as picons

    p = st.load()
    items = [b for b in blocks(p.manifest) if b.item]
    color = {b.id: ICON_COLORS[n % len(ICON_COLORS)] for n, b in enumerate(items)}
    todo = [b for b in items if (only is None or b.id in only)
            and (only is not None or p.wants_icon(b.id))  # icons off for an item: draw none for it
            and (force or only is not None or not picons.icon_path(st, p, b.id))]
    out: dict[str, str] = {}
    if not todo:
        return out
    progress(0.0, f"icons: drawing {len(todo)} in Flow")

    def done(bid: str, data: bytes | None, msg: str) -> None:
        if data:
            picons.upload(st, bid, round_icon(data, color[bid]))
            out[bid] = "ok"
        else:
            out[bid] = msg
        progress(len(out) / len(todo), f"icon {bid}: {'done' if data else msg} ({len(out)}/{len(todo)})")

    tasks = [(b.id, ICON_PROMPT.format(subject=(b.item.icon_query or b.item.name).strip())) for b in todo]
    flow_images.draw("1:1", tasks, done, concurrency=ch.images.flow_concurrency, model=ch.images.flow_model or None)
    return out


def chapters(st: pstore.ProjectStore, ch: pconfig.Channel, lang: str) -> str:
    """YouTube chapters (first at 0:00, ≥ 3 chapters, each ≥ 10 s) from the render timeline."""
    p = st.load()
    try:
        tl = render.timeline(st, p, ch, lang)
    except render.RenderError:
        return ""
    cands: list[tuple[float, str]] = []
    for b in tl.blocks:
        if b.kind == "item":
            cands.append((b.start, f"#{int(b.id[1:])} {b.name}"))
        else:
            cands.append((b.start, b.kind.title()))
    # YouTube: first chapter at 0:00, each at least 10 s long. A short intro folds into the first item.
    lines: list[tuple[float, str]] = []
    total = tl.blocks[-1].end if tl.blocks else 0.0
    for i, (t, name) in enumerate(cands):
        nxt = cands[i + 1][0] if i + 1 < len(cands) else total
        if nxt - t < 10 and name in ("Intro", "Outro"):
            continue
        lines.append((t, name))
    if lines:
        lines[0] = (0.0, lines[0][1])
    if len(lines) < 3:
        return ""

    def ts(s: float) -> str:
        s = int(s)
        return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"
    return "\n".join(f"{ts(t)} {name}" for t, name in lines)


def output_file(st: pstore.ProjectStore, rel: str) -> Path:
    return st.path(rel)


# ---------------------------------------------------------------- the viral "paint explainer" look
DOODLE_STYLE = (
    "Crude MS Paint doodle drawn quickly with a mouse. Stick figures with round empty heads and dot eyes, "
    "thin wobbly black lines (2-3 px), almost no colour: white fills, at most one small flat colour accent, "
    "no shading, no gradients, no textures, no 3D, no realistic details, childish and funny. "
    "Pure white background (#FFFFFF) with nothing else. No text, no letters, no speech bubbles. "
    "Centered, with a wide empty white margin; nothing touches the edges."
)

LOOKS: dict[str, dict[str, Any]] = {
    "paint": {  # like the viral "Every X Explained in a Simple Way" paint channels
        "default_bg": "#FFFFFF",
        # a plain line of the narration under the item's name, in the same hand-lettered font
        "captions": {"long_enabled": True, "long_position": "top", "long_size": 44, "font": "Comic Sans MS.ttf",
                     "color": "#1B1A17", "highlight": "#1B1A17", "highlight_bg": None, "outline": 0,
                     "max_words": 8, "max_chars": 48},
        "layout": {"overlay_font": "Bradley Hand Bold.ttf", "overlay_size": 80, "overlay_color": "#E0312B",
                   "overlay_outline": 0, "overlay_angle": 0.0, "icon_shape": "circle", "grid_labels": True,
                   "header": True, "header_font": "Comic Sans MS Bold.ttf", "header_size": 64,
                   "label_font": "Comic Sans MS Bold.ttf", "label_color": "#111111", "card_number": False},
        # between items: back to the grid of icons, a quick pan to the next one while its name is said
        "render": {"mini_title": False, "transition": "gridpan", "card_s": 1.2, "title_gap_s": 0.15,
                   "pan_s": 0.85, "grid_hold_s": 1.2, "card_zoom_s": 0.7, "grid_cols": 6},
        "default_sfx": None,  # no pop on every paragraph: only the whoosh of the grid pan, under soft music
        "card_sfx": "whoosh",
        "mix": {"sfx_db": -16.0, "music_db": -25.0},
        "thumb": {"style": "circles"},  # the format's thumbnail: round icons with names on white
        "voice": {"voices": {"en": {"voice": "en-US-BrianNeural", "rate": "+4%", "pitch": "-2Hz"},
                             "id": {"voice": "id-ID-ArdiNeural", "rate": "+2%", "pitch": "-6Hz"}}},
        "images": {"style": DOODLE_STYLE},
    },
    "classic": {},  # PaintExplainer's original look (coloured cartoon, yellow keywords, captions)
}


LOOK_KEYS = {k for look in LOOKS.values() for k in look}  # set by the look, not stored per channel


def look_of(channel) -> str:
    ov = (channel.visual or {}).get("explainer") if channel is not None else None
    return (ov or {}).get("_look", "classic")


# ---------------------------------------------------------------- subtitles (uploaded to YouTube as CC)
def subtitles_srt(st: pstore.ProjectStore, ch: pconfig.Channel, lang: str) -> str:
    p = st.load()
    tl = render.timeline(st, p, ch, lang)
    words = [w for b in tl.blocks for sg in b.segments for w in sg.words]
    cues: list[tuple[float, float, str]] = []
    cur: list = []
    for w in words:
        text = " ".join(x.text for x in cur + [w])
        if cur and (len(text) > 42 or w.end - cur[0].start > 3.2 or cur[-1].text.endswith((".", "?", "!"))):
            cues.append((cur[0].start, cur[-1].end, " ".join(x.text for x in cur)))
            cur = []
        cur.append(w)
    if cur:
        cues.append((cur[0].start, cur[-1].end, " ".join(x.text for x in cur)))

    def ts(t: float) -> str:
        ms = int(round(t * 1000))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    return "\n".join(f"{i}\n{ts(a)} --> {ts(b)}\n{t}\n" for i, (a, b, t) in enumerate(cues, 1))


# ---------------------------------------------------------------- best-practice checks
def checks(st: pstore.ProjectStore, ch: pconfig.Channel) -> list[dict[str, str]]:
    """What viral explainers do, checked against this project. level: good | tip | warn."""
    p = st.load()
    m = p.manifest
    out: list[dict[str, str]] = []

    def add(level: str, topic: str, msg: str) -> None:
        out.append({"level": level, "topic": topic, "message": msg})

    n = len(m.title(ch_lang := "en"))
    add("warn" if n > 70 else "good", "Title", f"{n} characters" + (" — YouTube cuts titles around 70 in search and on phones." if n > 70 else "."))
    if not m.intro and ch.render.transition == "gridpan":
        add("good", "Hook", "Opens on the grid of every item and starts #1 within 2 s, like the format's top videos.")
    elif not m.intro and (st.dir / INTRO_BACKUP).exists():
        add("good", "Hook", "No intro (your choice): the video starts straight at #1.")
    elif not m.intro:
        add("warn", "Hook", "No intro: open with a 5–15 s cold open (the most surprising item or a question) before #1.")
    else:
        hook_words = sum(len(b.narration.split()) for s in m.intro for b in s.beats)
        add("warn" if hook_words > 45 else "good", "Hook", f"Intro is {hook_words} words (~{hook_words * 60 // 160} s)." + (" Keep the hook under ~15 s: viewers decide in the first seconds." if hook_words > 45 else ""))
    beats = [b for blk in blocks(m) for b in blk.segments]
    avg = sum(len(b.narration.split()) for b in beats) / max(1, len(beats))
    add("tip" if avg > 16 else "good", "Beats", f"{len(beats)} beats, {avg:.0f} words each on average." + (" Shorter beats (8–14 words) keep a new drawing every 3–5 s." if avg > 16 else ""))
    s = pstore.status(st, p, ch)
    try:
        tl = render.timeline(st, p, ch, ch_lang)
        spoken = [w for b in tl.blocks for sg in b.segments for w in sg.words]
        dur = tl.duration
        if spoken:
            speech = spoken[-1].end - spoken[0].start
            wpm = len(spoken) / max(1.0, speech) * 60
            add("warn" if wpm > 185 else "good", "Pace", f"{wpm:.0f} words per minute." + (" Calm “explained simply” videos sit around 150–175: slow the voice (Look → Paint Explainer) or trim lines." if wpm > 185 else ""))
        longest = max((sg.end - sg.start for b in tl.blocks for sg in b.segments), default=0)
        add("tip" if longest > 7 else "good", "Visual change", f"Longest drawing stays {longest:.1f} s." + (" Split beats so the picture changes at least every 6–7 s." if longest > 7 else ""))
        outro = next((b for b in tl.blocks if b.kind == "outro"), None)
        if outro and outro.end - outro.start > 15:
            add("tip", "Outro", f"Outro is {outro.end - outro.start:.0f} s — keep it under 15 s; viewers leave at the outro.")
        mins = dur / 60
        add("tip" if mins < 8 else "good", "Length", f"{mins:.1f} min." + (" Videos of 8+ minutes can have mid-roll ads; 10–20 items usually gets there." if mins < 8 else " Long enough for mid-roll ads."))
    except render.RenderError:
        add("tip", "Pace", "Make the voice to check pace, shot length and video length.")
    missing_id = len(m.missing_lines("id")) if "id" in p.langs() else 0
    if missing_id:
        add("warn", "Indonesian", f"{missing_id} beats have no Indonesian line yet.")
    if s.get("blockers"):
        add("warn", "Render", "; ".join(s["blockers"]))
    return out


# ---- intro on/off ------------------------------------------------------------------------------
INTRO_BACKUP = "intro-removed.json"  # the intro taken out with "No intro", so it can be put back


def intro_state(st: pstore.ProjectStore) -> dict[str, Any]:
    m = st.load().manifest
    words = sum(len(b.narration.split()) for sg in m.intro for b in sg.beats)
    return {"on": bool(m.intro), "words": words, "can_restore": (st.dir / INTRO_BACKUP).exists()}


def set_intro(st: pstore.ProjectStore, on: bool) -> dict[str, Any]:
    """Take the intro out of the script (kept in intro-removed.json) or put it back. The voice must be made again
    after either; pictures already drawn for the intro are kept for when it comes back."""
    import json

    from paintx.schema import Manifest

    backup = st.dir / INTRO_BACKUP

    def change(p) -> None:
        d = p.manifest.model_dump(mode="json", by_alias=True, exclude_none=True)
        if on:
            if p.manifest.intro or not backup.exists():
                return
            d["intro"] = json.loads(backup.read_text(encoding="utf-8"))
        else:
            if not p.manifest.intro:
                return
            backup.write_text(json.dumps(d.get("intro") or [], ensure_ascii=False, indent=1), encoding="utf-8")
            d["intro"] = []
        p.manifest = Manifest.model_validate(d)

    st.update(change)
    if on and backup.exists() and st.load().manifest.intro:
        backup.unlink()
    return intro_state(st)


# ---- shorts: highlighted items only, or every item --------------------------------------------
SHORTS_BACKUP = "shorts-picked.json"  # the items that were highlights before "a short for every item"


def shorts_state(st: pstore.ProjectStore) -> dict[str, Any]:
    m = st.load().manifest
    picked = sum(1 for i in m.items if i.is_short_highlight)
    return {"items": len(m.items), "picked": picked, "every": bool(m.items) and picked == len(m.items),
            "can_restore": (st.dir / SHORTS_BACKUP).exists()}


def set_shorts_every(st: pstore.ProjectStore, every: bool) -> dict[str, Any]:
    """Make a short of every item (the original picks are kept aside), or go back to the original picks."""
    import json

    from paintx.schema import Manifest

    backup = st.dir / SHORTS_BACKUP

    def change(p) -> None:
        d = p.manifest.model_dump(mode="json", by_alias=True, exclude_none=True)
        items = d.get("items") or []
        if every:
            if not backup.exists():
                backup.write_text(json.dumps([bool(i.get("is_short_highlight")) for i in items]), encoding="utf-8")
            for i in items:
                i["is_short_highlight"] = True
        else:
            if not backup.exists():
                return
            flags = json.loads(backup.read_text(encoding="utf-8"))
            for i, f in zip(items, flags):
                i["is_short_highlight"] = bool(f)
        p.manifest = Manifest.model_validate(d)

    st.update(change)
    if not every and backup.exists():
        backup.unlink()
    return shorts_state(st)


# ---- item layout (zoom one by one, or grouped pages) and per-item icons ------------------------
def layout_state(st: pstore.ProjectStore) -> dict[str, Any]:
    from paintx.schema import GROUP_PAGE, LARGE_LIST

    p = st.load()
    n = len(p.manifest.items)
    return {"item_layout": p.item_layout, "group_style": p.group_style, "item_icons": p.item_icons,
            "icon_items": [b for b in p.icon_items], "items": n, "page": GROUP_PAGE[p.group_style],
            # a big list fights the zoom-in-on-every-icon format: suggest grouped with icons off (never forced)
            "suggest_grouped": n >= LARGE_LIST and (p.item_layout != "grouped" or p.item_icons == "all")}


def set_layout(st: pstore.ProjectStore, **changes: Any) -> dict[str, Any]:
    """Change how items come on screen and which get icons. Pictures, icons and the voice are all kept."""
    from paintx.schema import Project

    item_ids = {b.id for b in blocks(st.load().manifest) if b.item}

    def change(p) -> None:
        d = p.model_dump()
        for k, v in changes.items():
            if v is not None:
                d[k] = [i for i in v if i in item_ids] if k == "icon_items" else v
        q = Project.model_validate(d)  # validates the choices
        for k in ("item_layout", "group_style", "item_icons", "icon_items"):
            setattr(p, k, getattr(q, k))

    st.update(change)
    return layout_state(st)

