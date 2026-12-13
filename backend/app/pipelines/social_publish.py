"""Post finished content to TikTok, Facebook Pages and Instagram Reels."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from app.config import settings
from app.db import session_scope
from app.jobs import JobContext, handler
from app.models import Asset, Channel, Content, PlatformVideo
from app.providers import social


def set_post(cid: str, channel_id: str, **fields: Any) -> None:
    """Merge fields into content.posts[channel_id] (JSON column: reassign so SQLAlchemy sees the change)."""
    with session_scope() as db:
        c = db.get(Content, cid)
        if not c:
            return
        posts = dict(c.posts or {})
        posts[channel_id] = {**posts.get(channel_id, {}), **fields}
        c.posts = posts


@handler("social.post", queue="upload")
def post_to_platform(ctx: JobContext, p: dict[str, Any]) -> dict[str, Any]:
    cid, channel_id = p["content_id"], p["channel_id"]
    with session_scope() as db:
        c, ch = db.get(Content, cid), db.get(Channel, channel_id)
        if not c or not ch:
            raise social.SocialError("Video or account not found")
        platform, title, description, duration = ch.platform, c.title, c.description, c.duration_sec
        tags = " ".join(f"#{t.replace(' ', '')}" for t in (c.tags or [])[:8])
        a = db.get(Asset, c.video_asset_id) if c.video_asset_id else None
        video = settings.media_dir / a.path if a else None
    set_post(cid, channel_id, platform=platform, status="uploading", job_id=ctx.job_id, error=None)
    progress = lambda f, msg: ctx.progress(2 + 93 * f, msg)  # noqa: E731

    try:
        if not video or not video.exists():
            raise social.SocialError("The video file is missing — re-render it")
        caption = f"{title}\n\n{tags}".strip()
        if platform == "tiktok":
            r = social.tiktok_upload(channel_id, video, title=caption, mode=p.get("mode", "draft"), privacy=p.get("privacy", "SELF_ONLY"),
                                     allow_comment=p.get("allow_comment", True), on_progress=progress)
            drafted = r["status"] == "SEND_TO_USER_INBOX"
            url = None if drafted or not r.get("post_id") else f"https://www.tiktok.com/video/{r['post_id']}"
            result = {"external_id": r.get("post_id") or r["publish_id"], "url": url,
                      "status": "draft" if drafted else "done" if r["status"] == "PUBLISH_COMPLETE" else "processing"}
            msg = "Sent to your TikTok drafts — open TikTok to finish posting" if drafted else "Posted to TikTok"
        elif platform == "facebook":
            r = social.facebook_upload(channel_id, video, title=title, description=description, on_progress=progress)
            result, msg = {"external_id": r["video_id"], "url": r["url"], "status": "done"}, "Posted to Facebook"
        elif platform == "instagram":
            r = social.instagram_upload(channel_id, video, caption=f"{description or title}"[:2200], duration_sec=duration,
                                        share_to_feed=p.get("share_to_feed", True), on_progress=progress)
            result, msg = {"external_id": r["media_id"], "url": r.get("url"), "status": "done"}, "Posted to Instagram"
        else:
            raise social.SocialError(f"Posting to {platform} isn't supported here")
    except Exception as e:
        set_post(cid, channel_id, status="failed", error=str(e))
        raise

    set_post(cid, channel_id, **result, error=None, at=datetime.now(UTC).isoformat())
    with session_scope() as db:
        db.add(PlatformVideo(channel_id=channel_id, platform=platform, external_id=result["external_id"], content_id=cid,
                             title=title, url=result.get("url"), published_at=datetime.now(UTC), duration_sec=duration))
    ctx.progress(100, msg)
    return {**result, "message": msg}


def fail_interrupted_posts() -> None:
    """Startup: posts cut off by a restart can't resume — mark them failed so they can be posted again."""
    from sqlalchemy import select

    with session_scope() as db:
        for c in db.scalars(select(Content).where(Content.posts.is_not(None))):
            posts = dict(c.posts or {})
            stuck = {k: v for k, v in posts.items() if v.get("status") == "uploading"}
            for k, v in stuck.items():
                posts[k] = {**v, "status": "failed", "error": "Interrupted by a server restart — post again"}
            if stuck:
                c.posts = posts
