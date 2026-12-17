from __future__ import annotations

import re
import shutil
import uuid

import hashlib
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, RedirectResponse, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.assets import asset_file, project_dir, save_asset
from app.db import get_db
from app.jobs import BrowserBusy, enqueue, run_on_browser_thread
from app.library import MOOD_PROMPTS, add_track, fill_mix
from app.config import media_url
from app.content import apply_channel_defaults, with_exact_tracklist
from app.models import Asset, Brand, Channel, Content, ImageStyle, Job, LibraryTrack, now
from app.platforms import PLATFORMS, auth_platform
from app.audio.lofi_synth import MOODS as SYNTH_MOODS
from app.audio.lofi_synth import render_track
from app.config import settings
from app.providers.flow import FlowError, finish_signin, flow
from app.video import ffmpeg
from app.schemas import (
    AssetOut,
    BrandIn,
    BrandOut,
    SocialAppIn,
    SocialPostIn,
    ChannelIn,
    ChannelOut,
    ContentOut,
    ContentPatch,
    ContentStats,
    ImageGenerateIn,
    JobOut,
    LibraryFillGenerateIn,
    LibraryFillIn,
    LibraryGenerateIn,
    LibraryTrackOut,
    LofiMakeIn,
    LofiRenderIn,
    ManualStatsIn,
    BannerSpec,
    ChannelYouTubeIn,
    StyleIn,
    StyleOut,
    ThumbSpec,
    TrackPreviewIn,
    YouTubeUploadIn,
)
from app.providers import social, youtube

router = APIRouter(prefix="/api")


@router.get("/health")
def health():
    return {"ok": True}


# ---------------- styles ----------------
@router.get("/styles", response_model=list[StyleOut])
def list_styles(db: Session = Depends(get_db)):
    return db.scalars(select(ImageStyle).order_by(ImageStyle.builtin.desc(), ImageStyle.category, ImageStyle.name)).all()


@router.post("/styles", response_model=StyleOut, status_code=201)
def create_style(body: StyleIn, db: Session = Depends(get_db)):
    slug = re.sub(r"[^a-z0-9]+", "-", body.name.lower()).strip("-") or "style"
    sid = slug if not db.get(ImageStyle, slug) else f"{slug}-{uuid.uuid4().hex[:4]}"
    style = ImageStyle(id=sid, builtin=False, **body.model_dump())
    db.add(style)
    db.commit()
    return style


@router.put("/styles/{style_id}", response_model=StyleOut)
def update_style(style_id: str, body: StyleIn, db: Session = Depends(get_db)):
    style = db.get(ImageStyle, style_id)
    if not style:
        raise HTTPException(404, "Style not found")
    for k, v in body.model_dump().items():
        setattr(style, k, v)
    db.commit()
    return style


@router.delete("/styles/{style_id}", status_code=204)
def delete_style(style_id: str, db: Session = Depends(get_db)):
    style = db.get(ImageStyle, style_id)
    if not style:
        raise HTTPException(404, "Style not found")
    if style.builtin:
        raise HTTPException(400, "Built-in styles can't be deleted")
    db.delete(style)
    db.commit()


# ---------------- assets ----------------
@router.get("/projects/{project_id}/assets", response_model=list[AssetOut])
def list_assets(project_id: str, kind: str | None = None, db: Session = Depends(get_db)):
    q = select(Asset).where(Asset.project_id == project_id)
    if kind:
        q = q.where(Asset.kind == kind)
    return db.scalars(q.order_by(Asset.created_at.desc())).all()


@router.post("/projects/{project_id}/assets/upload", response_model=AssetOut, status_code=201)
def upload_image(project_id: str, file: UploadFile = File(...)):
    if not (file.content_type or "").startswith("image/"):
        raise HTTPException(400, "Only images can be uploaded here")
    ext = {"image/png": ".png", "image/webp": ".webp"}.get(file.content_type or "", ".jpg")
    dest = project_dir(project_id, "images") / f"upload-{uuid.uuid4().hex[:8]}{ext}"
    with dest.open("wb") as f:
        shutil.copyfileobj(file.file, f)
    return save_asset(project_id=project_id, kind="image", source="upload", path=dest, meta={"filename": file.filename})


@router.delete("/assets/{asset_id}", status_code=204)
def delete_asset(asset_id: str, db: Session = Depends(get_db)):
    asset = db.get(Asset, asset_id)
    if not asset:
        raise HTTPException(404, "Asset not found")
    asset_file(asset).unlink(missing_ok=True)
    db.delete(asset)
    db.commit()


# ---------------- images ----------------
@router.post("/projects/{project_id}/images/generate", response_model=JobOut, status_code=202)
def generate_images(project_id: str, body: ImageGenerateIn):
    job_type = "images.flow" if body.provider == "flow" else "images.local"
    return enqueue(job_type, body.model_dump(), project_id=project_id)


# ---------------- flow ----------------
# Last status seen, answered while a Flow job holds the browser thread (instead of waiting on it).
_last_flow = {"browser_open": False, "signed_in": None, "url": None, "signin_window_open": False}  # None: not checked yet


def _status_dict(s):
    _last_flow.update(browser_open=s.browser_open, signed_in=s.signed_in, url=s.url, signin_window_open=s.signin_window_open)
    return {**_last_flow, "busy": False}


def _busy_status(why: str):
    # A job is drawing in Flow, so the Chrome is open and (it was when the job started) signed in.
    # The job itself reports a signed-out Flow, so callers can go ahead and queue behind it.
    return {**_last_flow, "browser_open": True, "signed_in": True, "busy": True, "message": why}


@router.get("/flow/status")
def flow_status():
    try:
        return _status_dict(run_on_browser_thread(flow.status, timeout=20))
    except BrowserBusy as e:
        return _busy_status(str(e))


@router.post("/flow/signin")
def flow_signin(target: str = Query("flow", pattern="^(flow|music)$")):
    """Open a normal (non-automated) Chrome on the Flow profile so you can sign in (Flow or Flow Music)."""
    try:
        return run_on_browser_thread(lambda: flow.signin(target))
    except BrowserBusy as e:
        raise HTTPException(409, f"{e}. Wait for it to finish (see Jobs), then sign in.") from e


@router.post("/flow/signin/finish")
def flow_signin_finish():
    """Quit the sign-in Chrome window (saving the session) and reconnect the automation."""
    try:
        return _status_dict(run_on_browser_thread(flow.open))
    except BrowserBusy as e:
        return _busy_status(str(e))
    except FlowError as e:
        raise HTTPException(409, str(e)) from e


@router.post("/flow/open")
def flow_open():
    """Open the automated Flow window and report whether the saved session is signed in."""
    try:
        return _status_dict(run_on_browser_thread(flow.open))
    except BrowserBusy as e:
        return _busy_status(str(e))
    except FlowError as e:
        raise HTTPException(409, str(e)) from e


@router.get("/flow/health")
def flow_health(db: Session = Depends(get_db)):
    """Everything that decides whether Flow jobs can work: the Flow Chrome, LBRich's control of it, sign-in,
    what's running, and Flow's recent errors (quota, refusals)."""
    import json as _json
    import urllib.request

    from app.jobs import queue_busy
    from app.providers.flow import CDP_PORT, cdp_up

    out: dict = {"chrome_running": cdp_up(), "chrome_version": None, "flow_tab_open": False, "control_ok": None,
                 "control_error": None, "signed_in": _last_flow.get("signed_in"), "busy": queue_busy("browser"),
                 "running_job": None, "recent_errors": []}
    if out["chrome_running"]:
        try:
            ver = _json.loads(urllib.request.urlopen(f"http://127.0.0.1:{CDP_PORT}/json/version", timeout=2).read())
            out["chrome_version"] = (ver.get("Browser") or "").replace("Chrome/", "")
            tabs = _json.loads(urllib.request.urlopen(f"http://127.0.0.1:{CDP_PORT}/json/list", timeout=2).read())
            out["flow_tab_open"] = any(t.get("type") == "page" and "flow.google.com" in t.get("url", "") for t in tabs)
        except Exception:  # noqa: BLE001
            pass
    job = db.scalars(select(Job).where(Job.queue == "browser", Job.status == "running").limit(1)).first()
    if job:
        out["running_job"] = {"id": job.id, "type": job.type, "message": job.message, "progress": job.progress}
    if out["chrome_running"] and not out["busy"]:
        # A job proves control works; otherwise try attaching (this is what breaks after a Chrome update)
        def probe():
            from playwright.sync_api import sync_playwright

            flow.close()  # one Playwright per thread: drop the idle connection (it reconnects when needed)
            with sync_playwright() as pw:
                pw.chromium.connect_over_cdp(f"http://127.0.0.1:{CDP_PORT}").close()

        try:
            run_on_browser_thread(probe, timeout=20)
            out["control_ok"] = True
            # control works: look at sign-in for real (the remembered value is empty after a restart)
            out["signed_in"] = _status_dict(run_on_browser_thread(flow.status, timeout=20))["signed_in"]
        except BrowserBusy:
            pass
        except Exception as e:  # noqa: BLE001
            out["control_ok"], out["control_error"] = False, str(e).splitlines()[0][:300]
    elif out["busy"]:
        out["control_ok"] = True
    log_file = settings.media_dir / "explainer" / "flow-errors.log"
    if log_file.exists():
        lines = log_file.read_text(errors="replace").splitlines()[-200:]
        out["recent_errors"] = [{"at": ln[:19], "kind": ln[20:].split(" ", 1)[0], "text": ln[20:].split(": ", 1)[-1][:240]}
                                for ln in reversed(lines) if len(ln) > 20][:8]
    return out


@router.post("/flow/relaunch")
def flow_relaunch():
    """Quit the Flow Chrome (only the one on LBRich's Flow profile, never your own Chrome) and start it again.
    Fixes LBRich losing control of it after Chrome updates itself. You stay signed in."""
    from app.jobs import queue_busy
    from app.providers.flow import FlowError, launch_chrome

    if queue_busy("browser"):
        raise HTTPException(409, "A Flow job is running: cancel it or wait for it to finish first")

    def go():
        flow.close()
        if not finish_signin(timeout=20):
            raise FlowError("Couldn't quit the Flow Chrome: quit it yourself (⌘Q in that window), then try again")
        launch_chrome()
        return True

    try:
        run_on_browser_thread(go, timeout=60)
    except (BrowserBusy, FlowError) as e:
        raise HTTPException(409, str(e)) from e
    return {"ok": True}


@router.get("/flow/inspect")
def flow_inspect(click: str | None = None, role: str = "button", url: str | None = None,
                 fill_label: str | None = None, fill_text: str | None = None, wait_ms: int = 2500):
    """List visible controls (optionally after opening a URL / clicking one) to tune selectors."""
    if url and not url.startswith(("https://flow.google.com", "https://www.flowmusic.app", "https://flowmusic.app")):
        raise HTTPException(400, "Only Flow / Flow Music URLs")
    try:
        return run_on_browser_thread(lambda: flow.calibrate(click, role, wait_ms=wait_ms, url=url, fill_label=fill_label, fill_text=fill_text))
    except BrowserBusy as e:
        raise HTTPException(409, str(e)) from e
    except Exception as e:  # noqa: BLE001 - calibration is a dev tool; show the reason
        raise HTTPException(500, f"{type(e).__name__}: {e}") from e


# ---------------- lofi ----------------
@router.get("/lofi/sample")
def lofi_sample(
    mood: str = Query(...),
    bpm: int = Query(75, ge=40, le=160),
    seed: str = Query("sample", max_length=120),
    seconds: int = Query(30, ge=8, le=60),
):
    """Instant audio preview (cached). Same seed as a track = the opening of that track."""
    if mood not in SYNTH_MOODS:
        raise HTTPException(404, "Unknown mood")
    key = hashlib.sha1(f"{mood}|{bpm}|{seed}|{seconds}".encode()).hexdigest()[:16]
    out = settings.media_dir / "samples" / f"{mood}-{key}.m4a"
    if not out.exists():
        wav = out.with_suffix(".wav")
        render_track(wav, mood_id=mood, bpm=bpm, seconds=seconds, seed=seed, fade_out=2.0)
        ffmpeg.run(["-i", str(wav), "-af", "loudnorm=I=-14:TP=-1.5", "-c:a", "aac", "-b:a", "160k", str(out)])
        wav.unlink(missing_ok=True)
    return FileResponse(out, media_type="audio/mp4", headers={"Cache-Control": "public, max-age=86400"})


@router.post("/projects/{project_id}/lofi/render", response_model=JobOut, status_code=202)
def render_lofi(project_id: str, body: LofiRenderIn):
    return enqueue("lofi.render", body.model_dump(), project_id=project_id)


@router.get("/lofi/options")
def lofi_options():
    """Colour palettes and visual formats for the simple lo-fi creator."""
    from app.pipelines.lofi_make import FORMATS, PALETTES

    return {"palettes": [{"id": k, "name": v["name"], "hex": v["hex"]} for k, v in PALETTES.items()],
            "formats": [{"id": k, "name": v["name"]} for k, v in FORMATS.items()]}


@router.post("/projects/{project_id}/lofi/make", response_model=JobOut, status_code=202)
def make_lofi(project_id: str, body: LofiMakeIn):
    """Music (unused library songs + fresh Flow Music), one Flow picture, then render — in one go."""
    return enqueue("lofi.make", body.model_dump(), project_id=project_id)


@router.post("/projects/{project_id}/lofi/preview", response_model=JobOut, status_code=202)
def preview_lofi(project_id: str, body: TrackPreviewIn):
    return enqueue("lofi.preview", body.model_dump(), project_id=project_id)


# ---------------- track library ----------------
@router.get("/library/prompts")
def library_prompts():
    return MOOD_PROMPTS


@router.get("/library/tracks", response_model=list[LibraryTrackOut])
def library_tracks(mood: str | None = None, db: Session = Depends(get_db)):
    q = select(LibraryTrack)
    if mood:
        q = q.where(LibraryTrack.mood_id == mood)
    return db.scalars(q.order_by(LibraryTrack.created_at.desc())).all()


@router.post("/library/tracks/generate", response_model=JobOut, status_code=202)
def library_generate(body: LibraryGenerateIn):
    """Generate new songs in Flow Music and add them to the mood's library."""
    return enqueue("music.flow", body.model_dump())


@router.post("/library/tracks/generate-until", response_model=JobOut, status_code=202)
def library_generate_until(body: LibraryFillGenerateIn):
    """Keep generating Flow Music songs (in batches) until the mood's library holds `minutes` of music."""
    return enqueue("music.flow.fill", body.model_dump())


@router.post("/library/tracks/upload", response_model=LibraryTrackOut, status_code=201)
def library_upload(mood: str = Query(...), file: UploadFile = File(...)):
    if not (file.content_type or "").startswith("audio/"):
        raise HTTPException(400, "Only audio files can be uploaded here")
    tmp = settings.media_dir / "tmp" / f"up-{uuid.uuid4().hex[:8]}-{file.filename or 'track'}"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    with tmp.open("wb") as f:
        shutil.copyfileobj(file.file, f)
    title = (file.filename or "Uploaded track").rsplit(".", 1)[0]
    return add_track(mood_id=mood, src=tmp, title=title, source="upload")


@router.patch("/library/tracks/{track_id}", response_model=LibraryTrackOut)
def library_update(track_id: str, title: str | None = None, favorite: bool | None = None, db: Session = Depends(get_db)):
    t = db.get(LibraryTrack, track_id)
    if not t:
        raise HTTPException(404, "Track not found")
    if title is not None:
        t.title = title[:200]
    if favorite is not None:
        t.favorite = favorite
    db.commit()
    return t


@router.delete("/library/tracks/{track_id}", status_code=204)
def library_delete(track_id: str, db: Session = Depends(get_db)):
    t = db.get(LibraryTrack, track_id)
    if not t:
        raise HTTPException(404, "Track not found")
    (settings.media_dir / t.path).unlink(missing_ok=True)
    db.delete(t)
    db.commit()


@router.post("/library/fill", response_model=list[LibraryTrackOut])
def library_fill(body: LibraryFillIn):
    """Pick library tracks to fill a mix of `minutes` (least-used first)."""
    return fill_mix(body.mood_id, body.minutes)


# ---------------- content (finished videos) ----------------
def _content_out(db: Session, c: Content) -> ContentOut:
    from app.publishing import publish_state

    out = ContentOut.model_validate(c)
    out.publish = publish_state(c, db.get(Channel, c.channel_id) if c.channel_id else None)
    for field, aid in (("video_url", c.video_asset_id), ("thumbnail_url", c.thumbnail_asset_id), ("audio_url", c.audio_asset_id)):
        a = db.get(Asset, aid) if aid else None
        setattr(out, field, media_url(a.path) if a else None)
    return out


@router.get("/content", response_model=list[ContentOut])
def list_content(status: str | None = None, mood: str | None = None, q: str | None = None,
                 channel: str | None = None, brand: str | None = None, bin: bool = False, db: Session = Depends(get_db)):
    """Finished videos. `bin=true` lists the recycle bin instead."""
    query = select(Content).where(Content.deleted_at.is_not(None) if bin else Content.deleted_at.is_(None))
    if brand:
        query = query.where(Content.channel_id.in_(select(Channel.id).where(Channel.brand_id == brand)))
    if channel == "none":
        query = query.where(Content.channel_id.is_(None))
    elif channel:
        query = query.where(Content.channel_id == channel)
    if status:
        query = query.where(Content.status == status)
    elif not bin:
        query = query.where(Content.status != "archived")
    if mood:
        query = query.where(Content.mood_id == mood)
    if q:
        query = query.where(Content.title.ilike(f"%{q}%"))
    return [_content_out(db, c) for c in db.scalars(query.order_by(Content.created_at.desc()))]


@router.get("/content/stats", response_model=ContentStats)
def content_stats(db: Session = Depends(get_db)):
    every = list(db.scalars(select(Content)))
    rows = [c for c in every if c.deleted_at is None]
    by: dict[str, int] = {}
    for c in rows:
        by[c.status] = by.get(c.status, 0) + 1
    return ContentStats(total=len(rows), in_bin=len(every) - len(rows), by_status=by, total_duration_sec=sum(c.duration_sec for c in rows),
                        total_size_bytes=sum(c.size_bytes for c in rows))


@router.get("/content/{content_id}", response_model=ContentOut)
def get_content(content_id: str, db: Session = Depends(get_db)):
    c = db.get(Content, content_id)
    if not c:
        raise HTTPException(404, "Content not found")
    return _content_out(db, c)


@router.patch("/content/{content_id}", response_model=ContentOut)
def update_content(content_id: str, body: ContentPatch, db: Session = Depends(get_db)):
    from datetime import UTC, datetime

    c = db.get(Content, content_id)
    if not c:
        raise HTTPException(404, "Content not found")
    data = body.model_dump(exclude_unset=True)
    old_when, old_status = c.scheduled_at, c.status
    if "channel_id" in data:
        if data["channel_id"] and not db.get(Channel, data["channel_id"]):
            raise HTTPException(400, "Unknown channel")
        c.channel_id = data["channel_id"] or None
    for k in ("title", "description", "tags", "published_url", "notes"):
        if k in data and data[k] is not None:
            setattr(c, k, [t.strip() for t in data[k] if t.strip()] if k == "tags" else data[k])
    if data.get("scheduled_at"):
        c.scheduled_at = data["scheduled_at"]
        if "status" not in data and c.status in ("draft", "ready"):
            c.status = "scheduled"
    if data.get("clear_schedule"):
        c.scheduled_at = None
        if c.status == "scheduled" and "status" not in data:
            c.status = "ready"
    if data.get("status"):
        c.status = data["status"]
        if c.status == "published" and not c.published_at:
            c.published_at = datetime.now(UTC)
        if c.status == "scheduled" and not c.scheduled_at:
            raise HTTPException(400, "Pick a publish date to schedule")
    if (c.scheduled_at, c.status) != (old_when, old_status):
        from app import publishing

        try:
            publishing.on_schedule_change(c, old_when if old_status == "scheduled" else None)
        except youtube.YouTubeError as e:
            db.rollback()
            raise HTTPException(400, f"YouTube didn't accept the new time: {e}") from e
    db.commit()
    if c.status == "scheduled":
        from app import publishing

        publishing.kick(c.id)
    return _content_out(db, c)


@router.post("/content/{content_id}/publish-retry", response_model=ContentOut)
def retry_publish(content_id: str, db: Session = Depends(get_db)):
    """Try a scheduled upload again now (after a failure or a sign-in)."""
    from app import publishing

    c = db.get(Content, content_id)
    if not c:
        raise HTTPException(404, "Content not found")
    if c.upload_status in ("failed", "rejected"):
        c.upload_status, c.upload_error = None, None
    c.schedule_attempts = 0
    db.commit()
    publishing.check(c.id)
    db.refresh(c)
    return _content_out(db, c)


@router.post("/content/{content_id}/apply-channel-defaults", response_model=ContentOut)
def content_apply_channel(content_id: str, db: Session = Depends(get_db)):
    """Apply the assigned channel's title template, description footer and tags."""
    c = db.get(Content, content_id)
    if not c:
        raise HTTPException(404, "Content not found")
    ch = db.get(Channel, c.channel_id) if c.channel_id else None
    if not ch:
        raise HTTPException(400, "Assign a channel first")
    c.title, c.description, c.tags = apply_channel_defaults(ch, c.title, c.description, list(c.tags or []), c.mood_id or "", c.duration_sec)
    db.commit()
    return _content_out(db, c)


# ---------------- thumbnail editor ----------------
@router.get("/thumbnails/options")
def thumbnail_options():
    from app.video.thumb_editor import DEFAULT_SPEC, LAYOUTS, available_fonts

    return {"fonts": available_fonts(), "layouts": LAYOUTS, "defaults": DEFAULT_SPEC}


def _content_or_404(db: Session, content_id: str) -> Content:
    c = db.get(Content, content_id)
    if not c:
        raise HTTPException(404, "Content not found")
    return c


@router.get("/content/{content_id}/thumbnail/editor")
def thumbnail_editor_state(content_id: str, db: Session = Depends(get_db)):
    from app import thumbnails

    c = _content_or_404(db, content_id)
    return {"spec": thumbnails.default_spec(db, c), "sources": thumbnails.sources(db, c), "context": thumbnails.context(db, c)}


@router.get("/content/{content_id}/frame")
def content_frame(content_id: str, t: float = Query(3, ge=0), db: Session = Depends(get_db)):
    from app import thumbnails

    c = _content_or_404(db, content_id)
    try:
        return FileResponse(thumbnails.frame_path(db, c, t), media_type="image/jpeg")
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from e


@router.post("/content/{content_id}/thumbnail/preview")
def thumbnail_preview(content_id: str, spec: ThumbSpec, db: Session = Depends(get_db)):
    from app import thumbnails

    c = _content_or_404(db, content_id)
    data = thumbnails.render_jpeg(db, c, spec.model_dump())
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "no-store", "X-Bytes": str(len(data))})


@router.post("/content/{content_id}/thumbnail", response_model=ContentOut)
def thumbnail_save(content_id: str, spec: ThumbSpec, db: Session = Depends(get_db)):
    from app import thumbnails

    c = _content_or_404(db, content_id)
    thumbnails.save(db, c, spec.model_dump())
    return _content_out(db, c)


@router.post("/channels/{channel_id}/thumbnail-style", response_model=ChannelOut)
def channel_thumbnail_style(channel_id: str, spec: ThumbSpec, db: Session = Depends(get_db)):
    """Save the look (layout, font, colours, texts with placeholders) as this channel's default."""
    from app import thumbnails

    ch = db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(404, "Channel not found")
    ch.visual = {**(ch.visual or {}), "thumbnail": thumbnails.channel_style(spec.model_dump())}
    db.commit()
    return _channel_out(db, ch)


@router.post("/content/{content_id}/sync-tracklist", response_model=ContentOut)
def sync_tracklist(content_id: str, db: Session = Depends(get_db)):
    """Rewrite the description's tracklist block with the render's exact timestamps."""
    c = db.get(Content, content_id)
    if not c:
        raise HTTPException(404, "Content not found")
    c.description = with_exact_tracklist(c.description, c.tracklist)
    db.commit()
    return _content_out(db, c)


@router.delete("/content/bin", status_code=204)
def empty_bin(db: Session = Depends(get_db)):
    """Permanently delete everything in the recycle bin."""
    for c in list(db.scalars(select(Content).where(Content.deleted_at.is_not(None)))):
        _purge_content(db, c)
    db.commit()


@router.post("/content/{content_id}/restore", response_model=ContentOut)
def restore_content(content_id: str, db: Session = Depends(get_db)):
    c = db.get(Content, content_id)
    if not c:
        raise HTTPException(404, "Content not found")
    c.deleted_at = None
    db.commit()
    return _content_out(db, c)


@router.delete("/content/{content_id}", status_code=204)
def delete_content(content_id: str, permanent: bool = False, db: Session = Depends(get_db)):
    """Move to the recycle bin; `permanent=true` (only from the bin) deletes the files for good."""
    c = db.get(Content, content_id)
    if not c:
        raise HTTPException(404, "Content not found")
    if not permanent:
        c.deleted_at = c.deleted_at or now()
        db.commit()
        return
    if c.deleted_at is None:
        raise HTTPException(400, "Move it to the recycle bin first")
    _purge_content(db, c)
    db.commit()


def _purge_content(db: Session, c: Content) -> None:
    """Delete the video, its audio, loop and thumbnail files, and the record."""
    ids = {c.video_asset_id, c.thumbnail_asset_id, c.audio_asset_id}
    if c.render_job_id:  # the loop clip from the same render
        ids |= {a.id for a in db.scalars(select(Asset).where(Asset.project_id == c.project_id)) if (a.meta or {}).get("job_id") == c.render_job_id}
    for aid in ids - {None}:
        a = db.get(Asset, aid)
        if a:
            (settings.media_dir / a.path).unlink(missing_ok=True)
            db.delete(a)
    db.delete(c)


# ---------------- platforms & channels ----------------
@router.get("/platforms")
def platforms():
    return PLATFORMS


def _channel_out(db: Session, ch: Channel) -> ChannelOut:
    out = ChannelOut.model_validate(ch)
    out.can_upload = bool(PLATFORMS.get(ch.platform, {}).get("upload")) and ch.connected
    out.content_count = db.scalar(select(func.count()).select_from(Content).where(Content.channel_id == ch.id, Content.deleted_at.is_(None))) or 0
    return out


@router.get("/channels", response_model=list[ChannelOut])
def list_channels(db: Session = Depends(get_db)):
    return [_channel_out(db, c) for c in db.scalars(select(Channel).order_by(Channel.created_at))]


@router.post("/channels", response_model=ChannelOut, status_code=201)
def create_channel(body: ChannelIn, db: Session = Depends(get_db)):
    from app.brands import brand_for_new_channel

    ch = Channel(**body.model_dump())
    db.add(ch)
    brand_for_new_channel(db, ch)
    db.commit()
    return _channel_out(db, ch)


@router.put("/channels/{channel_id}", response_model=ChannelOut)
def update_channel(channel_id: str, body: ChannelIn, db: Session = Depends(get_db)):
    ch = db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(404, "Channel not found")
    data = body.model_dump()
    if not data["brand_id"] or not db.get(Brand, data["brand_id"]):
        data.pop("brand_id")  # keep the current brand
    if data["platform"] != ch.platform and ch.connected:
        raise HTTPException(400, "Disconnect the channel before changing its platform")
    for k, v in data.items():
        setattr(ch, k, v)
    db.commit()
    return _channel_out(db, ch)


@router.delete("/channels/{channel_id}", status_code=204)
def delete_channel(channel_id: str, db: Session = Depends(get_db)):
    """Removes the channel and its sign-in. Its videos are kept (unassigned)."""
    ch = db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(404, "Channel not found")
    _remove_channel(db, ch)
    db.commit()


def _remove_channel(db: Session, ch: Channel) -> None:
    if auth_platform(ch.platform) == "youtube":
        youtube.disconnect(ch.id)
    else:
        social.disconnect(ch.id)
    for c in db.scalars(select(Content).where(Content.channel_id == ch.id)):
        c.channel_id = None
    from app.models import DailyMetric, MetricSnapshot, PlatformVideo

    for model in (DailyMetric, MetricSnapshot, PlatformVideo):
        db.query(model).filter(model.channel_id == ch.id).delete()
    db.delete(ch)


# ---------------- brands ----------------
def _brand_out(db: Session, b: Brand) -> BrandOut:
    out = BrandOut.model_validate(b)
    out.formats = [b.niche_id] + [f for f in (b.formats or []) if f != b.niche_id]
    out.goal = {k: int(v) for k, v in (b.goal or {}).items() if v}
    out.channels = [_channel_out(db, c) for c in db.scalars(select(Channel).where(Channel.brand_id == b.id).order_by(Channel.created_at))]
    return out


@router.get("/brands/summary")
def brands_summary(db: Session = Depends(get_db)):
    """Per brand: what's ready, what's next, what's being made, what needs fixing, and the week's goal."""
    from app.brand_summary import summaries

    return summaries(db)


@router.get("/brands", response_model=list[BrandOut])
def list_brands(db: Session = Depends(get_db)):
    return [_brand_out(db, b) for b in db.scalars(select(Brand).order_by(Brand.created_at))]


@router.post("/brands", response_model=BrandOut, status_code=201)
def create_brand(body: BrandIn, db: Session = Depends(get_db)):
    b = Brand(**body.model_dump())
    db.add(b)
    db.commit()
    return _brand_out(db, b)


@router.put("/brands/{brand_id}", response_model=BrandOut)
def update_brand(brand_id: str, body: BrandIn, db: Session = Depends(get_db)):
    """Rename/recolour a brand; its format and colour are copied to all its accounts."""
    b = db.get(Brand, brand_id)
    if not b:
        raise HTTPException(404, "Brand not found")
    for k, v in body.model_dump(exclude_unset=True).items():  # leave formats/goal alone when not sent
        setattr(b, k, v)
    for ch in db.scalars(select(Channel).where(Channel.brand_id == b.id)):
        ch.niche_id, ch.color = b.niche_id, b.color
    db.commit()
    return _brand_out(db, b)


@router.delete("/brands/{brand_id}", status_code=204)
def delete_brand(brand_id: str, db: Session = Depends(get_db)):
    """Removes the brand and all its accounts (and their sign-ins). Videos are kept, unassigned."""
    b = db.get(Brand, brand_id)
    if not b:
        raise HTTPException(404, "Brand not found")
    for ch in list(db.scalars(select(Channel).where(Channel.brand_id == b.id))):
        _remove_channel(db, ch)
    db.delete(b)
    db.commit()


@router.post("/channels/{channel_id}/connect")
def connect_channel(channel_id: str, return_to: str = "/channels", db: Session = Depends(get_db)):
    ch = db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(404, "Channel not found")
    back = return_to if return_to.startswith("/") else "/channels"
    try:
        if auth_platform(ch.platform) == "youtube":
            return {"url": youtube.start_auth(ch.id, back)}
        return {"url": social.start_auth(ch.platform, ch.id, back)}
    except (youtube.YouTubeError, social.SocialError) as e:
        raise HTTPException(400, str(e)) from e


def _sync_channel(db: Session, ch: Channel) -> None:
    info = youtube.channel_info(ch.id) if auth_platform(ch.platform) == "youtube" else social.channel_info(ch.id, ch.platform)
    ch.connected = info["connected"]
    ch.stats = {k: v for k, v in (ch.stats or {}).items() if k != "error"}  # clear stale errors
    if info["connected"] and not info.get("channel") and not info.get("error") and auth_platform(ch.platform) == "youtube":
        info["error"] = "This Google account has no YouTube channel — create one on youtube.com or reconnect with the right account."
    if info.get("channel"):
        c = info["channel"]
        ch.external_id, ch.external_title, ch.avatar_url = c["id"], c["title"], c.get("thumbnail")
        ch.stats = {"subscribers": c.get("subscribers"), "videos": c.get("videos")}
    if info.get("error"):
        ch.stats = {**(ch.stats or {}), "error": info["error"]}
    db.commit()


@router.post("/channels/{channel_id}/refresh", response_model=ChannelOut)
def refresh_channel(channel_id: str, db: Session = Depends(get_db)):
    ch = db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(404, "Channel not found")
    _sync_channel(db, ch)
    return _channel_out(db, ch)


@router.post("/channels/{channel_id}/disconnect", response_model=ChannelOut)
def disconnect_channel(channel_id: str, db: Session = Depends(get_db)):
    ch = db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(404, "Channel not found")
    if auth_platform(ch.platform) == "youtube":
        youtube.disconnect(ch.id)
    else:
        social.disconnect(ch.id)
    ch.connected, ch.stats = False, {}
    db.commit()
    return _channel_out(db, ch)


# ---------------- channel management (YouTube) ----------------
def _yt_channel(db: Session, channel_id: str) -> Channel:
    ch = db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(404, "Channel not found")
    if auth_platform(ch.platform) != "youtube" or not youtube.is_connected(ch.id):
        raise HTTPException(400, "Connect this YouTube channel first")
    return ch


@router.get("/channels/{channel_id}/youtube")
def channel_youtube_details(channel_id: str, db: Session = Depends(get_db)):
    ch = _yt_channel(db, channel_id)
    try:
        d = youtube.channel_details(ch.id)
    except youtube.YouTubeError as e:
        raise HTTPException(400, str(e)) from e
    d["can_manage"] = youtube.has_manage(ch.id)
    d["banner_spec"] = (ch.visual or {}).get("banner")
    return d


@router.put("/channels/{channel_id}/youtube")
def channel_youtube_update(channel_id: str, body: ChannelYouTubeIn, db: Session = Depends(get_db)):
    ch = _yt_channel(db, channel_id)
    try:
        fields = body.model_dump(exclude_unset=True)
        details = {k: fields[k] for k in ("description", "keywords", "country", "default_language", "unsubscribed_trailer") if k in fields}
        if details:
            youtube.update_details(ch.id, **details)
        if "localizations" in fields and fields["localizations"] is not None:
            youtube.update_localizations(ch.id, fields["localizations"])
        if fields.get("made_for_kids") is not None:
            youtube.set_made_for_kids(ch.id, fields["made_for_kids"])
    except youtube.YouTubeError as e:
        raise HTTPException(400, str(e)) from e
    return channel_youtube_details(channel_id, db)


def _banner_ctx(ch: Channel) -> dict[str, str]:
    return {"channel": ch.name, "title": ch.name, "length": "", "mood": ""}


def _banner_base(db: Session, ch: Channel, spec: dict):
    from PIL import Image

    src = spec.get("source") or {}
    if src.get("asset_id"):
        a = db.get(Asset, src["asset_id"])
        if a and a.kind == "image" and (settings.media_dir / a.path).exists():
            return Image.open(settings.media_dir / a.path)
    return Image.new("RGB", (2560, 1440), ch.color or "#6c4df7")


@router.get("/banners/options")
def banner_options():
    from app.video.banner import BANNER_LAYOUTS, DEFAULT_BANNER, SAFE_H, SAFE_W

    return {"layouts": BANNER_LAYOUTS, "defaults": DEFAULT_BANNER, "safe": {"w": SAFE_W, "h": SAFE_H}, "size": {"w": 2560, "h": 1440}}


@router.post("/channels/{channel_id}/banner/preview")
def banner_preview(channel_id: str, spec: BannerSpec, db: Session = Depends(get_db)):
    from app.video.banner import render_banner, to_banner_jpeg

    ch = db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(404, "Channel not found")
    sd = spec.model_dump()
    img = render_banner(_banner_base(db, ch, sd), sd, _banner_ctx(ch)).resize((1280, 720))
    return Response(to_banner_jpeg(img), media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.post("/channels/{channel_id}/banner")
def banner_apply(channel_id: str, spec: BannerSpec, db: Session = Depends(get_db)):
    """Render the full 2560×1440 banner, keep it in LBRich and set it on YouTube."""
    from app.video.banner import render_banner, to_banner_jpeg

    ch = _yt_channel(db, channel_id)
    sd = spec.model_dump()
    data = to_banner_jpeg(render_banner(_banner_base(db, ch, sd), sd, _banner_ctx(ch)))
    out = project_dir(f"channel-{ch.id}", "banners") / f"banner-{uuid.uuid4().hex[:8]}.jpg"
    out.write_bytes(data)
    try:
        url = youtube.upload_banner(ch.id, out)
    except youtube.YouTubeError as e:
        raise HTTPException(400, str(e)) from e
    ch.visual = {**(ch.visual or {}), "banner": sd}
    db.commit()
    return {"url": url, "file": f"/media/{out.relative_to(settings.media_dir).as_posix()}", "bytes": len(data)}


@router.post("/channels/{channel_id}/watermark")
def watermark_set(channel_id: str, file: UploadFile = File(...), timing: str = Query("offsetFromStart", pattern="^(offsetFromStart|offsetFromEnd)$"),
                  offset_ms: int = Query(0, ge=0), duration_ms: int | None = Query(None, ge=1000), db: Session = Depends(get_db)):
    from PIL import Image

    ch = _yt_channel(db, channel_id)
    raw = file.file.read(1_100_000)
    if len(raw) > 1_048_576:
        raise HTTPException(400, "Watermark images must be 1 MB or smaller")
    out = project_dir(f"channel-{ch.id}", "watermark") / f"wm-{uuid.uuid4().hex[:6]}{'.png' if (file.content_type or '').endswith('png') else '.jpg'}"
    out.write_bytes(raw)
    with Image.open(out) as im:
        if abs(im.width - im.height) > 2 or not (150 <= im.width <= 1920):
            out.unlink(missing_ok=True)
            raise HTTPException(400, "Watermarks must be square, between 150×150 and 1920×1920 px")
    try:
        youtube.set_watermark(ch.id, out, timing=timing, offset_ms=offset_ms, duration_ms=duration_ms)
    except youtube.YouTubeError as e:
        raise HTTPException(400, str(e)) from e
    return {"ok": True}


@router.delete("/channels/{channel_id}/watermark", status_code=204)
def watermark_remove(channel_id: str, db: Session = Depends(get_db)):
    ch = _yt_channel(db, channel_id)
    try:
        youtube.remove_watermark(ch.id)
    except youtube.YouTubeError as e:
        raise HTTPException(400, str(e)) from e


# ---------------- YouTube API app (shared by all YouTube channels) ----------------
@router.get("/youtube/app")
def youtube_app():
    return youtube.app_status()


@router.post("/youtube/client-secret")
def youtube_client_secret(file: UploadFile = File(...)):
    """Store your Google OAuth client JSON (kept in backend/secrets/, never sent anywhere but Google)."""
    try:
        return youtube.save_client_secret(file.file.read(1_000_000))
    except youtube.YouTubeError as e:
        raise HTTPException(400, str(e)) from e


@router.get("/youtube/auth/callback")
def youtube_auth_callback(state: str = "", code: str | None = None, error: str | None = None, db: Session = Depends(get_db)):
    base = settings.frontend_url

    def fail(back: str, reason: str) -> RedirectResponse:
        sep = "&" if "?" in back else "?"
        return RedirectResponse(f"{base}{back}{sep}{urlencode({'youtube': 'error', 'reason': reason})}")

    if error or not code:
        return fail(youtube.return_to_for(state), error or "cancelled")
    back = youtube.return_to_for(state, forget=False)
    try:
        channel_id, back = youtube.finish_auth(state, code)
        ch = db.get(Channel, channel_id)
        if ch:
            _sync_channel(db, ch)
            # The same YouTube channel shouldn't be linked to two LBRich channels.
            if ch.external_id:
                dup = db.scalar(select(Channel).where(Channel.external_id == ch.external_id, Channel.id != ch.id, Channel.connected))
                if dup:
                    youtube.disconnect(ch.id)
                    ch.connected = False
                    db.commit()
                    return fail(back, f"That YouTube channel is already connected as “{dup.name}”")
    except Exception as e:  # noqa: BLE001
        return fail(back, str(e)[:120])
    sep = "&" if "?" in back else "?"
    return RedirectResponse(f"{base}{back}{sep}youtube=connected")


# ---------------- TikTok / Facebook / Instagram ----------------
@router.get("/social/apps")
def social_apps():
    return social.app_status()


@router.post("/social/apps/{provider}")
def social_app_save(provider: str, body: SocialAppIn):
    """Store the TikTok client key/secret or Meta app id/secret (backend/secrets/, never sent anywhere but the platform)."""
    if provider not in ("tiktok", "meta"):
        raise HTTPException(404, "Unknown provider")
    try:
        social.save_app(provider, body.key, body.secret)
    except social.SocialError as e:
        raise HTTPException(400, str(e)) from e
    return social.app_status()


def _social_callback(db: Session, state: str, code: str | None, error: str | None, label: str):
    base = settings.frontend_url

    def fail(back: str, reason: str) -> RedirectResponse:
        sep = "&" if "?" in back else "?"
        return RedirectResponse(f"{base}{back}{sep}{urlencode({'social': 'error', 'label': label, 'reason': reason})}")

    if error or not code:
        return fail(social.return_to_for(state), error or "cancelled")
    back = social.return_to_for(state, forget=False)
    try:
        entry = social.finish_auth(state, code)
        back = entry["return_to"]
        ch = db.get(Channel, entry["channel_id"])
        if ch:
            _sync_channel(db, ch)
    except Exception as e:  # noqa: BLE001
        return fail(back, str(e)[:160])
    sep = "&" if "?" in back else "?"
    return RedirectResponse(f"{base}{back}{sep}{urlencode({'social': 'connected', 'label': label})}")


@router.get("/tiktok/auth/callback")
def tiktok_auth_callback(state: str = "", code: str | None = None, error: str | None = None, db: Session = Depends(get_db)):
    return _social_callback(db, state, code, error, "TikTok")


@router.get("/meta/auth/callback")
def meta_auth_callback(state: str = "", code: str | None = None, error: str | None = None, db: Session = Depends(get_db)):
    return _social_callback(db, state, code, error, "Facebook")


@router.get("/channels/{channel_id}/meta/pages")
def meta_pages(channel_id: str):
    return social.meta_choices(channel_id)


@router.post("/channels/{channel_id}/meta/page", response_model=ChannelOut)
def meta_pick_page(channel_id: str, page_id: str = Query(...), db: Session = Depends(get_db)):
    ch = db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(404, "Channel not found")
    try:
        social.meta_pick(channel_id, page_id)
    except social.SocialError as e:
        raise HTTPException(400, str(e)) from e
    _sync_channel(db, ch)
    return _channel_out(db, ch)


@router.get("/channels/{channel_id}/tiktok/creator")
def tiktok_creator(channel_id: str):
    try:
        return social.tiktok_creator(channel_id)
    except social.SocialError as e:
        raise HTTPException(400, str(e)) from e


@router.post("/content/{content_id}/post", response_model=JobOut, status_code=202)
def content_post_social(content_id: str, body: SocialPostIn, db: Session = Depends(get_db)):
    """Post to a TikTok, Facebook Page or Instagram account."""
    c, ch = db.get(Content, content_id), db.get(Channel, body.channel_id)
    if not c or not ch:
        raise HTTPException(404, "Video or account not found")
    if ch.platform not in ("tiktok", "facebook", "instagram"):
        raise HTTPException(400, "Use the YouTube upload for YouTube accounts")
    if not social.is_connected(ch.id):
        raise HTTPException(400, f"Sign in to {PLATFORMS[ch.platform]['name']} for “{ch.name}” first (Brands → Manage)")
    if (c.posts or {}).get(ch.id, {}).get("status") == "uploading":
        raise HTTPException(409, "Already posting to this account")
    params = body.model_dump(mode="json")
    params["content_id"] = content_id
    return enqueue("social.post", params, project_id=c.project_id)


@router.post("/content/{content_id}/youtube", response_model=JobOut, status_code=202)
def content_upload_youtube(content_id: str, body: YouTubeUploadIn, db: Session = Depends(get_db)):
    c = db.get(Content, content_id)
    if not c:
        raise HTTPException(404, "Content not found")
    if c.upload_status == "uploading":
        raise HTTPException(409, "This video is already uploading")
    channel_id = body.channel_id or c.channel_id
    ch = db.get(Channel, channel_id) if channel_id else None
    if not ch:
        raise HTTPException(400, "Assign this video to a channel first")
    if auth_platform(ch.platform) != "youtube":
        raise HTTPException(400, f"Uploading to {PLATFORMS[ch.platform]['name']} isn't supported yet — download the video and post it manually")
    if not youtube.is_connected(ch.id):
        raise HTTPException(400, f"Connect “{ch.name}” on the Channels page first")
    if len(c.title) > 100:
        raise HTTPException(400, "YouTube titles are limited to 100 characters")
    params = body.model_dump(mode="json")
    params["content_id"], params["channel_id"] = content_id, ch.id
    return enqueue("youtube.upload", params, project_id=c.project_id)


# ---------------- analytics ----------------
@router.post("/analytics/sync", response_model=JobOut, status_code=202)
def analytics_sync():
    return enqueue("analytics.sync", {})


@router.get("/analytics/overview")
def analytics_overview(days: int = Query(28, ge=7, le=365), platform: str | None = None, db: Session = Depends(get_db)):
    from app import analytics

    return analytics.overview(db, days, platform)


@router.get("/analytics/channels/{channel_id}")
def analytics_channel(channel_id: str, days: int = Query(28, ge=7, le=365), db: Session = Depends(get_db)):
    from app import analytics

    ch = db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(404, "Channel not found")
    return analytics.channel_detail(db, ch, days)


@router.get("/analytics/videos/{video_id}")
def analytics_video(video_id: str, days: int = Query(28, ge=7, le=365), db: Session = Depends(get_db)):
    from app import analytics
    from app.models import PlatformVideo

    pv = db.get(PlatformVideo, video_id)
    if not pv:
        raise HTTPException(404, "Video not found")
    return analytics.video_detail(db, pv, days)


@router.get("/analytics/content/{content_id}")
def analytics_for_content(content_id: str, db: Session = Depends(get_db)):
    """Which platform posts belong to an LBRich video (it may be on several channels)."""
    from app.models import PlatformVideo

    return [{"id": v.id, "channel_id": v.channel_id, "platform": v.platform, "views": v.views, "url": v.url}
            for v in db.scalars(select(PlatformVideo).where(PlatformVideo.content_id == content_id))]


@router.post("/analytics/manual", status_code=201)
def analytics_manual(body: ManualStatsIn, db: Session = Depends(get_db)):
    """Record stats you read off TikTok / Instagram / Facebook (lifetime totals as of `date`)."""
    from datetime import UTC, datetime

    from app import analytics

    if not db.get(Channel, body.channel_id):
        raise HTTPException(404, "Channel not found")
    analytics.manual_entry(db, channel_id=body.channel_id, captured=body.date or datetime.now(UTC), followers=body.followers,
                           views=body.views, likes=body.likes, comments=body.comments, shares=body.shares, post=body.post)
    return {"ok": True}


# ---------------- jobs ----------------
@router.get("/jobs", response_model=list[JobOut])
def list_jobs(status: str | None = None, limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db)):
    """Newest first. status: active (queued + running), or one status (failed, done, cancelled...)."""
    from app.jobs import fail_stale_jobs

    fail_stale_jobs()
    q = select(Job).order_by(Job.created_at.desc()).limit(limit)
    if status == "active":
        q = q.where(Job.status.in_(["queued", "running"]))
    elif status:
        q = q.where(Job.status == status)
    return db.scalars(q).all()


@router.post("/jobs/{job_id}/cancel", response_model=JobOut)
def cancel_job(job_id: str, db: Session = Depends(get_db)):
    from app.jobs import request_cancel

    try:
        request_cancel(job_id)
    except KeyError as e:
        raise HTTPException(404, "Job not found") from e
    db.expire_all()
    return db.get(Job, job_id)


@router.post("/jobs/{job_id}/retry", response_model=JobOut, status_code=202)
def retry_job(job_id: str, db: Session = Depends(get_db)):
    from app.jobs import retry

    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    if job.status in ("queued", "running"):
        raise HTTPException(409, "It's still running")
    return retry(job_id)


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: str, db: Session = Depends(get_db)):
    from app.jobs import fail_stale_jobs

    fail_stale_jobs()
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return job


@router.get("/projects/{project_id}/jobs", response_model=list[JobOut])
def project_jobs(project_id: str, db: Session = Depends(get_db)):
    from app.jobs import fail_stale_jobs

    fail_stale_jobs()
    return db.scalars(select(Job).where(Job.project_id == project_id).order_by(Job.created_at.desc()).limit(30)).all()
