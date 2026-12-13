"""Scheduled videos actually go out.

A finished video with a date (status "scheduled") on a signed-in YouTube channel is uploaded as private with
YouTube's publishAt, so YouTube makes it public at that time even if LBRich is off. A background check every
few minutes uploads new ones, retries failures, follows date changes, and marks videos published once they're live.
Everything else (no channel, not signed in, a platform LBRich can't post to) gets a plain reason.
"""

from __future__ import annotations

import logging
import threading
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select

from app.db import session_scope
from app.models import Channel, Content

log = logging.getLogger("lbrich.publish")

INTERVAL_SEC = 180
LEAD = timedelta(minutes=15)  # an upload needs at least this long before the publish time
MAX_ATTEMPTS = 3
RETRY_AFTER = timedelta(minutes=20)

# state -> (short label for the UI)
LABELS = {
    "none": "Not scheduled",
    "queued": "Uploads in a few minutes",
    "uploading": "Uploading",
    "uploaded": "On YouTube, goes public on time",
    "needs_signin": "Channel not signed in",
    "no_channel": "No channel",
    "manual": "Post it yourself",
    "too_late": "Missed the upload window",
    "failed": "Upload failed",
    "published": "Published",
}


def _aware(d: datetime | None) -> datetime | None:
    return d if d is None or d.tzinfo else d.replace(tzinfo=UTC)


def publish_state(c: Content, ch: Channel | None) -> dict[str, Any]:
    """Where a video stands on its way out: {state, label, problem, fix}."""
    from app.platforms import PLATFORMS, auth_platform
    from app.providers import youtube

    def out(state: str, problem: str | None = None, fix: str | None = None) -> dict[str, Any]:
        return {"state": state, "label": LABELS[state], "problem": problem, "fix": fix}

    if c.status == "published":
        return out("published")
    if c.status != "scheduled" or not c.scheduled_at:
        return out("none")
    when = _aware(c.scheduled_at)
    if not ch:
        return out("no_channel", "This video has no channel, so it can't be uploaded.", "pick_channel")
    if auth_platform(ch.platform) != "youtube":
        return out("manual", f"LBRich can't post to {PLATFORMS.get(ch.platform, {}).get('name', ch.platform)} on a schedule. Post it yourself at this time.")
    if c.upload_status == "uploading":
        return out("uploading")
    if c.youtube_video_id and c.upload_status == "done":
        return out("uploaded", c.upload_warning)
    if c.upload_status in ("failed", "rejected"):
        tries = f" (tried {c.schedule_attempts}×)" if c.schedule_attempts else ""
        return out("failed", (c.upload_error or "The upload failed") + tries, "retry")
    if not youtube.is_connected(ch.id):
        return out("needs_signin", f"Sign in to “{ch.name}” on YouTube so it can be uploaded before {when:%d %b %H:%M} UTC.", "sign_in")
    if when - datetime.now(UTC) < LEAD:
        return out("too_late", "It's too close to the time to upload safely. Pick a later time, or upload it now from the video.", "reschedule")
    return out("queued")


def _claim(c: Content, todo: list[tuple[str, dict[str, Any], str]]) -> None:
    """Mark the video as uploading and note the job to start once this session is saved."""
    c.schedule_attempts = (c.schedule_attempts or 0) + 1
    c.upload_status, c.upload_error = "uploading", None
    todo.append((c.id, {"content_id": c.id, "channel_id": c.channel_id, "privacy": "private",
                        "publish_at": _aware(c.scheduled_at).isoformat(), "set_thumbnail": True}, c.project_id))


def _start(todo: list[tuple[str, dict[str, Any], str]]) -> None:
    from app.jobs import enqueue

    for cid, params, project_id in todo:
        job = enqueue("youtube.upload", params, project_id=project_id)
        with session_scope() as db:
            c = db.get(Content, cid)
            if c and c.upload_status == "uploading" and c.upload_job_id in (None, job.id):
                c.upload_job_id = job.id


def check(content_id: str | None = None) -> dict[str, int]:
    """One pass over scheduled videos (or just one). Safe to run any time."""
    from app.providers import youtube

    done = {"uploads": 0, "published": 0, "retries": 0}
    todo: list[tuple[str, dict[str, Any], str]] = []
    now = datetime.now(UTC)
    with session_scope() as db:
        q = select(Content).where(Content.deleted_at.is_(None), Content.status == "scheduled")
        if content_id:
            q = q.where(Content.id == content_id)
        for c in db.scalars(q).all():
            ch = db.get(Channel, c.channel_id) if c.channel_id else None
            st = publish_state(c, ch)["state"]
            try:
                if st == "queued":
                    _claim(c, todo)
                    done["uploads"] += 1
                elif st == "failed" and c.upload_status == "failed" and (c.schedule_attempts or 0) < MAX_ATTEMPTS \
                        and now - _aware(c.updated_at) > RETRY_AFTER and _aware(c.scheduled_at) - now > LEAD \
                        and youtube.is_connected(c.channel_id):
                    _claim(c, todo)
                    done["retries"] += 1
                elif st == "uploaded" and _aware(c.scheduled_at) <= now:
                    vs = youtube.video_status(c.channel_id, c.youtube_video_id)
                    if vs.get("privacy") == "public":
                        c.status, c.youtube_privacy = "published", "public"
                        c.published_at = c.published_at or c.scheduled_at
                        done["published"] += 1
                    elif not vs.get("exists"):
                        c.upload_status, c.upload_error = "failed", youtube.describe_problem(vs)
                    elif now - _aware(c.scheduled_at) > timedelta(hours=1):
                        c.upload_warning = "YouTube hasn't made it public yet. Check it in YouTube Studio."
            except Exception as e:  # noqa: BLE001 - one bad video shouldn't stop the rest
                log.warning("publish check for %s failed: %s", c.id, e)
    _start(todo)
    return done


def on_schedule_change(c: Content, old_when: datetime | None) -> None:
    """Called when a video's date is set, moved or cleared (inside the request's session)."""
    from app.providers import youtube

    new_when = _aware(c.scheduled_at) if c.status == "scheduled" else None
    if c.youtube_video_id and c.upload_status == "done" and c.youtube_privacy != "public":
        if new_when != _aware(old_when):
            youtube.set_publish_at(c.channel_id, c.youtube_video_id, new_when)  # raises YouTubeError with a plain reason
        return
    if new_when and new_when != _aware(old_when):
        c.schedule_attempts = 0
        if c.upload_status in ("failed", "rejected"):
            c.upload_status, c.upload_error = None, None


def kick(content_id: str) -> None:
    """Check one video right away (after the request commits)."""
    threading.Timer(1.0, lambda: _safe(lambda: check(content_id))).start()


def _safe(fn) -> None:
    try:
        fn()
    except Exception:  # noqa: BLE001
        log.exception("publish check failed")


def start(stop: threading.Event) -> None:
    def loop():
        if stop.wait(30):
            return
        while not stop.is_set():
            _safe(check)
            if stop.wait(INTERVAL_SEC):
                return

    threading.Thread(target=loop, name="publish-scheduler", daemon=True).start()
