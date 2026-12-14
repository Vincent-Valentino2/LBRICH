"""Thumbnail editor backend: sources, context, preview and save."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.assets import project_dir, rel
from app.config import settings
from app.models import Asset, Channel, Content, ExplainerProject, Job, new_id
from app.video import ffmpeg
from app.video.thumb_editor import DEFAULT_SPEC, SHORT_SIZE, W, H, render, to_jpeg

MOOD_LABEL = {
    "study": "Study Lofi", "rainy": "Rainy Day Lofi", "sleep": "Sleep Lofi", "cozy": "Cozy Winter Lofi",
    "cafe": "Café Jazz", "melancholy": "Sad Lofi", "sunset": "Summer Lofi", "midnight": "Midnight Lofi",
}
STYLE_KEYS = [k for k in DEFAULT_SPEC if k not in ("source", "zoom", "focus_x", "focus_y")]
# The minimal Shorts look: the item's round icon and its name on paper, nothing else.
ITEM_SPEC: dict[str, Any] = {"layout": "item", "font": "avenir-heavy", "uppercase": False, "headline": "{item}",
                             "headline_size": 84, "headline_color": "#111111", "subtitle": "", "badge": "",
                             "stroke": 0, "shadow": False, "overlay_strength": 1.0, "vignette": 0}


def size(c: Content) -> tuple[int, int]:
    """Shorts get a vertical thumbnail (they are shown 9:16), everything else YouTube's 16:9."""
    return SHORT_SIZE if (c.kind or "").endswith("_short") else (W, H)


def human_length(sec: float) -> str:
    h, m = int(sec // 3600), int(round(sec % 3600 / 60))
    if h and m >= 50:
        h, m = h + 1, 0
    if h:
        return f"{h} hour{'s' if h > 1 else ''}" + (f" {m} min" if m >= 10 else "")
    return f"{max(1, m)} min"


def explainer_item(db: Session, c: Content) -> dict[str, Any] | None:
    """For an explainer short: its item's name and round icon file."""
    if not (c.kind or "").startswith("explainer") or not (c.project_id or "").startswith("explainer-"):
        return None
    ep = db.get(ExplainerProject, c.project_id[len("explainer-"):])
    key = next((k for k, v in (ep.content_ids or {}).items() if v == c.id), None) if ep else None
    if not key:
        return None
    try:
        from app import explainer as ex
        from paintx.icons import icon_path
        st = ex.store(ep.id)
        p = st.load()
        out = p.outputs.get(key)
        if not out or not out.block:
            return None
        b = next((b for b in ex.blocks(p.manifest) if b.id == out.block and b.item), None)
        if not b:
            return None
        return {"name": b.item.label(out.lang or "en"), "icon": icon_path(st, p, b.id)}
    except Exception:  # a missing or broken project just means no item
        return None


def context(db: Session, c: Content) -> dict[str, str]:
    ch = db.get(Channel, c.channel_id) if c.channel_id else None
    item = explainer_item(db, c)
    explainer = (c.kind or "").startswith("explainer")
    return {"title": c.title, "length": human_length(c.duration_sec),
            "mood": "" if explainer else MOOD_LABEL.get(c.mood_id or "", "Lofi"),
            "channel": ch.name if ch else "", "item": item["name"] if item else c.title.replace("#shorts", "").strip()}


def _original_image(db: Session, c: Content) -> Asset | None:
    job = db.get(Job, c.render_job_id) if c.render_job_id else None
    aid = (job.params or {}).get("image_asset_id") if job else None
    return db.get(Asset, aid) if aid else None


def sources(db: Session, c: Content) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    orig = _original_image(db, c)
    if orig:
        out.append({"kind": "asset", "asset_id": orig.id, "url": f"/media/{orig.path}", "label": "Video background"})
    for a in db.scalars(select(Asset).where(Asset.project_id == c.project_id, Asset.kind == "image").order_by(Asset.created_at.desc())):
        if not orig or a.id != orig.id:
            out.append({"kind": "asset", "asset_id": a.id, "url": f"/media/{a.path}", "label": {"flow": "Flow image", "upload": "Upload"}.get(a.source, "Image")})
    d = max(1.0, c.duration_sec)
    for frac in (0.0, 0.5):
        t = round(min(d - 1, max(2.0, d * frac)), 1)
        out.append({"kind": "frame", "t": t, "url": f"/api/content/{c.id}/frame?t={t}", "label": f"Frame at {int(t // 60)}:{int(t % 60):02d}"})
    return out


def frame_path(db: Session, c: Content, t: float) -> Path:
    video = db.get(Asset, c.video_asset_id) if c.video_asset_id else None
    if not video:
        raise FileNotFoundError("This content has no video")
    out = project_dir(c.project_id, "frames") / f"{c.id}-{int(t * 10)}.jpg"
    if not out.exists():
        ffmpeg.run(["-ss", str(t), "-i", str(settings.media_dir / video.path), "-frames:v", "1", "-q:v", "2", str(out)])
    return out


def default_spec(db: Session, c: Content) -> dict[str, Any]:
    if c.thumbnail_spec:
        return {**DEFAULT_SPEC, **c.thumbnail_spec}
    ch = db.get(Channel, c.channel_id) if c.channel_id else None
    spec = dict(DEFAULT_SPEC)
    saved = ((ch.visual or {}).get("thumbnail") or {}) if ch else {}
    if ch:
        spec["accent"] = ch.color
    if c.kind == "explainer_short" and saved.get("layout") != "item":
        spec.update(ITEM_SPEC)  # Shorts start minimal: icon + name (unless the channel saved its own item style)
    else:
        spec.update(saved)
    srcs = sources(db, c)
    spec["source"] = {k: v for k, v in srcs[0].items() if k in ("kind", "asset_id", "t")} if srcs else None
    return spec


def base_image(db: Session, c: Content, source: dict[str, Any] | None) -> Image.Image:
    if source and source.get("kind") == "asset" and source.get("asset_id"):
        a = db.get(Asset, source["asset_id"])
        if a and a.kind == "image" and (settings.media_dir / a.path).exists():
            return Image.open(settings.media_dir / a.path)
    t = float((source or {}).get("t") or 3.0)
    return Image.open(frame_path(db, c, t))


def render_jpeg(db: Session, c: Content, spec: dict[str, Any]) -> bytes:
    item = explainer_item(db, c)
    icon = Image.open(item["icon"]) if item and item.get("icon") else None
    img = render(base_image(db, c, spec.get("source")), spec, context(db, c), icon, size(c))
    return to_jpeg(img)


def save(db: Session, c: Content, spec: dict[str, Any]) -> Asset:
    data = render_jpeg(db, c, spec)
    out = project_dir(c.project_id, "renders") / f"thumb-edit-{uuid.uuid4().hex[:8]}.jpg"
    out.write_bytes(data)
    # replace the previous editor thumbnail (the original render thumbnail is kept)
    prev = db.get(Asset, c.thumbnail_asset_id) if c.thumbnail_asset_id else None
    if prev and (prev.meta or {}).get("editor"):
        (settings.media_dir / prev.path).unlink(missing_ok=True)
        db.delete(prev)
    a = Asset(id=new_id(), project_id=c.project_id, kind="thumbnail", source="editor", path=rel(out),
              width=size(c)[0], height=size(c)[1], meta={"editor": True, "content_id": c.id})
    db.add(a)
    c.thumbnail_asset_id, c.thumbnail_spec = a.id, spec
    db.commit()
    return a


def channel_style(spec: dict[str, Any]) -> dict[str, Any]:
    """The reusable part of a spec (no image or crop) for a channel."""
    return {k: spec[k] for k in STYLE_KEYS if k in spec}
