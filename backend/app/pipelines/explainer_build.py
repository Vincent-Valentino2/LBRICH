from __future__ import annotations

import io
from typing import Any

from PIL import Image

from app import explainer as ex
from app.config import settings
from app.db import session_scope
from app.jobs import JobContext, handler
from app.models import Asset, Channel, Content, ExplainerProject, new_id
from app.video import ffmpeg


@handler("explainer.build", queue="browser")
def build_explainer(ctx: JobContext, p: dict[str, Any]) -> dict[str, Any]:
    pid = p["pid"]
    with session_scope() as db:
        ep = db.get(ExplainerProject, pid)
        ch_row = db.get(Channel, ep.channel_id) if ep and ep.channel_id else None
        if ch_row:
            db.expunge(ch_row)
    ch = ex.engine_channel(ch_row)
    st = ex.store(pid)
    report = ex.build(st, ch, steps=p.get("steps"), draft=p.get("draft", False), force=p.get("force", False),
                      keys=p.get("keys"), progress=lambda f, m: ctx.progress(min(99, f * 100), m))
    if (not p.get("steps") or "render" in p["steps"]) and not p.get("draft"):
        ctx.progress(99, "Adding videos to Content")
        report["content"] = register_outputs(pid)
    return {"report": {k: (v if isinstance(v, (bool, int, str, list, dict)) else str(v)) for k, v in report.items()}}


@handler("explainer.stylelab", queue="browser")
def style_lab(ctx: JobContext, p: dict[str, Any]) -> dict[str, Any]:
    from app import stylelab

    run = stylelab.draw(p["run_id"], ctx.progress, p.get("styles"), p.get("missing_only", False))
    ok = sum(1 for s in run["results"].values() for r in s.values() if r.get("file"))
    ctx.progress(100, f"{ok} pictures drawn")
    return {"run_id": run["id"], "ok": ok}


def _asset(db, project_id: str, kind: str, path, source: str = "explainer", **kw) -> Asset:
    rel = path.resolve().relative_to(settings.media_dir.resolve()).as_posix()
    a = Asset(id=new_id(), project_id=project_id, kind=kind, source=source, path=rel, **kw)
    db.add(a)
    db.flush()
    return a


def _thumb_jpeg(src, dst) -> None:
    im = Image.open(src).convert("RGB")
    if im.size != (1280, 720):
        im = im.resize((1280, 720))
    for q in (90, 84, 76, 68):
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=q, optimize=True)
        if buf.tell() < 2_000_000:
            break
    dst.write_bytes(buf.getvalue())


def register_outputs(pid: str) -> list[str]:
    """Finished (non-draft) long videos and shorts → Content records, updated in place on re-render."""
    st = ex.store(pid)
    proj = st.load()
    m = proj.manifest
    made: list[str] = []
    with session_scope() as db:
        ep = db.get(ExplainerProject, pid)
        ch_row = db.get(Channel, ep.channel_id) if ep and ep.channel_id else None
        ch = ex.engine_channel(ch_row)
        ids = dict(ep.content_ids or {}) if ep else {}
        item_names = {b.id: b.item for b in ex.blocks(m) if b.item}
        for key, out in proj.outputs.items():
            if out.draft or out.kind not in ("long", "short"):
                continue
            video = st.path(out.file)
            if not video.exists():
                continue
            lang = out.lang or "en"
            c = db.get(Content, ids[key]) if key in ids else None
            if c is None:
                c = Content(id=new_id(), project_id=f"explainer-{pid}", kind=f"explainer_{out.kind}", title="", status="ready")
                db.add(c)
            c.channel_id = ep.channel_id if ep else None
            duration = ffmpeg.probe_duration(video)
            if out.kind == "long":
                c.title = m.title(lang)[:100]
                chap = ex.chapters(st, ch, lang)
                c.description = c.description or (f"{m.title(lang)}\n\n{chap}" if chap else m.title(lang))
                thumb_out = proj.outputs.get(f"thumb-{lang}") or proj.outputs.get("thumb")
                c.tracklist = [{"title": line.split(" ", 1)[1], "start_sec": _secs(line.split(" ", 1)[0])} for line in chap.splitlines()] if chap else []
                srt = st.dir / "out" / f"subtitles-{lang}.srt"
                srt.write_text(ex.subtitles_srt(st, ch, lang), encoding="utf-8")
                for old_sub in db.query(Asset).filter(Asset.kind == "subtitles", Asset.project_id == c.project_id).all():
                    if (old_sub.meta or {}).get("content_id") == c.id:
                        db.delete(old_sub)
                _asset(db, c.project_id, "subtitles", srt, meta={"content_id": c.id, "lang": lang})
            else:
                item = item_names.get(out.block or "")
                name = item.label(lang) if item else (out.block or "Short")
                hook = item.hook(lang) if item else None
                c.title = (f"{hook} #shorts" if hook else f"{name} #shorts")[:100]
                c.description = c.description or (f"{name} — from “{m.title(lang)}”" + (f"\n\n{hook}" if hook else ""))
                thumb_out = None
            c.duration_sec = duration
            c.size_bytes = video.stat().st_size
            old = db.get(Asset, c.video_asset_id) if c.video_asset_id else None
            if not old or old.path != video.resolve().relative_to(settings.media_dir.resolve()).as_posix():
                c.video_asset_id = _asset(db, c.project_id, "video", video, duration_sec=duration, meta={"explainer": pid, "output": key}).id
            thumb_dst = st.dir / "out" / f"lbrich-thumb-{key}.jpg"
            if thumb_out and st.path(thumb_out.file).exists():
                _thumb_jpeg(st.path(thumb_out.file), thumb_dst)
            else:
                ffmpeg.run(["-ss", str(min(3.0, duration / 2)), "-i", str(video), "-frames:v", "1", "-q:v", "3", str(thumb_dst)])
            if not c.thumbnail_spec:  # keep a thumbnail designed in LBRich
                c.thumbnail_asset_id = _asset(db, c.project_id, "thumbnail", thumb_dst, meta={"explainer": pid}).id
            ids[key] = c.id
            made.append(c.id)
        if ep:
            ep.content_ids = ids
    return made


def _secs(ts: str) -> float:
    parts = [int(x) for x in ts.split(":")]
    return float(sum(v * 60 ** i for i, v in enumerate(reversed(parts))))
