"""Publish finished content to YouTube."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

from app.config import settings
from app.db import session_scope
from app.jobs import JobContext, handler
from app.models import Asset, Content
from app.providers import youtube


def _file(asset_id: str | None):
    if not asset_id:
        return None
    with session_scope() as db:
        a = db.get(Asset, asset_id)
        return settings.media_dir / a.path if a else None


@handler("youtube.upload", queue="upload")
def upload_to_youtube(ctx: JobContext, p: dict[str, Any]) -> dict[str, Any]:
    cid = p["content_id"]
    with session_scope() as db:
        c = db.get(Content, cid)
        if not c:
            raise youtube.YouTubeError("Content not found")
        title, description, tags = c.title, c.description, list(c.tags or [])
        channel_id = p.get("channel_id") or c.channel_id
        if not channel_id:
            raise youtube.YouTubeError("Assign this video to a channel first")
        video, thumb = _file(c.video_asset_id), _file(c.thumbnail_asset_id)
        resume_uri = c.upload_session_uri if p.get("resume") else None
        if not resume_uri:
            c.upload_session_uri = None
        c.upload_status, c.upload_error, c.upload_warning, c.upload_job_id = "uploading", None, None, ctx.job_id

    def save_session(uri: str) -> None:
        with session_scope() as db:
            c = db.get(Content, cid)
            if c:
                c.upload_session_uri = uri

    try:
        if not video or not video.exists():
            raise youtube.YouTubeError("The video file is missing — re-render it")
        publish_at = datetime.fromisoformat(p["publish_at"]) if p.get("publish_at") else None
        if publish_at and publish_at <= datetime.now(UTC):
            raise youtube.YouTubeError("The scheduled time is in the past — pick a future time or upload now")
        with session_scope() as db:
            duration = db.get(Content, cid).duration_sec
        if duration > youtube.SHORT_LIMIT_SEC:
            ctx.progress(1, "Checking the channel can take long videos")
            long_ok = youtube.long_uploads_status(channel_id)
            if long_ok != "allowed":
                raise youtube.YouTubeError(
                    f"This video is {int(duration // 60)} minutes long, but the channel can only upload up to 15 minutes until it's "
                    f"verified. Verify it at {youtube.VERIFY_URL} (one-time phone code), then upload again."
                )
        size_mb = video.stat().st_size / 1e6
        ctx.progress(1, f"{'Resuming upload of' if resume_uri else 'Uploading'} {size_mb:,.0f} MB to YouTube")
        video_id = youtube.upload(
            video, channel_id=channel_id, title=title, description=description, tags=tags, privacy=p.get("privacy", "private"),
            publish_at=publish_at, made_for_kids=p.get("made_for_kids", False),
            notify_subscribers=p.get("notify_subscribers", True),
            category_id=p.get("category_id") or youtube.MUSIC_CATEGORY,
            default_language=p.get("default_language"),
            license=p.get("license") or "youtube",
            embeddable=p.get("embeddable", True),
            public_stats_viewable=p.get("public_stats_viewable", True),
            contains_synthetic_media=p.get("contains_synthetic_media"),
            on_progress=lambda f: ctx.progress(1 + 92 * f, f"Uploading {f * size_mb:,.0f}/{size_mb:,.0f} MB to YouTube"),
            resume_uri=resume_uri, on_session=save_session,
        )
        with session_scope() as db:
            c = db.get(Content, cid)
            if c:  # bytes are all on YouTube; remember the id now in case we're cut off while it processes
                c.upload_session_uri, c.youtube_video_id = None, video_id
        warning = None
        if p.get("set_thumbnail", True) and thumb and thumb.exists():
            ctx.progress(95, "Setting thumbnail")
            warning = youtube.set_thumbnail(channel_id, video_id, thumb)
    except Exception as e:
        with session_scope() as db:
            c = db.get(Content, cid)
            if c:
                c.upload_status, c.upload_error, c.upload_session_uri = "failed", str(e), None
        raise

    # YouTube can still reject the video while processing it — watch for that.
    problem = None
    for i in range(30):  # up to ~10 minutes
        ctx.progress(96, "Waiting for YouTube to process the video")
        vs = youtube.video_status(channel_id, video_id)
        problem = youtube.describe_problem(vs)
        if problem or vs.get("upload_status") == "processed":
            break
        time.sleep(20)
    if problem:
        with session_scope() as db:
            c = db.get(Content, cid)
            if c:
                c.upload_status, c.upload_error = "rejected", problem
                c.youtube_video_id = None
        raise youtube.YouTubeError(problem)

    # Subtitles (explainers): real CC instead of burned-in captions
    with session_scope() as db:
        subs = [(settings.media_dir / a.path, (a.meta or {}).get("lang", "en")) for a in db.query(Asset).filter(Asset.kind == "subtitles").all()
                if (a.meta or {}).get("content_id") == cid]
    for srt, lang in subs:
        if srt.exists():
            ctx.progress(98, f"Uploading {lang.upper()} subtitles")
            try:
                youtube.upload_captions(channel_id, video_id, srt, lang)
            except youtube.YouTubeError as e:
                warning = f"{warning + ' · ' if warning else ''}Subtitles not added: {e}"

    privacy = "private" if publish_at else p.get("privacy", "private")
    with session_scope() as db:
        c = db.get(Content, cid)
        assert c
        c.youtube_video_id, c.youtube_privacy, c.channel_id = video_id, privacy, channel_id
        c.published_url = f"https://youtu.be/{video_id}"
        c.upload_status, c.upload_warning, c.uploaded_at = "done", warning, datetime.now(UTC)
        if publish_at:
            c.status, c.scheduled_at = "scheduled", publish_at
        elif privacy in ("public", "unlisted"):
            c.status = "published"
            c.published_at = c.published_at or datetime.now(UTC)
        # private uploads keep their status (ready) — they're on YouTube but not visible
    msg = f"Uploaded to YouTube ({privacy}{', goes public ' + publish_at.strftime('%b %d %H:%M') if publish_at else ''})"
    ctx.progress(100, msg)
    return {"video_id": video_id, "url": f"https://youtu.be/{video_id}", "studio_url": f"https://studio.youtube.com/video/{video_id}/edit", "warning": warning}


def resume_interrupted_uploads() -> int:
    """Startup: continue YouTube uploads a restart cut off; ones that can't continue are marked failed.

    Runs after `recover_interrupted`, so the old job is already marked failed."""
    import json

    from sqlalchemy import select

    from app.jobs import enqueue
    from app.models import Job

    resumed = 0
    with session_scope() as db:
        stuck = list(db.scalars(select(Content).where(Content.upload_status == "uploading")))
        todo = []
        for c in stuck:
            job = db.get(Job, c.upload_job_id) if c.upload_job_id else None
            params = job.params if job else None
            if isinstance(params, str):
                params = json.loads(params)
            if c.youtube_video_id:
                # All bytes arrived before the restart; YouTube is processing it.
                c.upload_status = "done"
                c.published_url = c.published_url or f"https://youtu.be/{c.youtube_video_id}"
                c.upload_warning = "LBRich restarted while YouTube processed this video — check it in YouTube Studio."
            elif c.upload_session_uri and params:
                todo.append((dict(params, resume=True), c.project_id))
            else:
                c.upload_status = "failed"
                c.upload_error = ("Upload interrupted by a server restart. Upload again — if YouTube Studio shows an "
                                  "unfinished copy of this video, delete that copy there.")
    for params, project_id in todo:
        enqueue("youtube.upload", params, project_id=project_id)
        resumed += 1
    return resumed
