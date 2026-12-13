"""Content records: one per finished video, created automatically by renders."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select

from app.config import settings
from app.db import session_scope
from app.models import Asset, Channel, Content, Job, new_id

TRACKLIST_HEADER = "🎧 Tracklist"


def ts(sec: float) -> str:
    s = int(round(sec))
    h, m, x = s // 3600, s % 3600 // 60, s % 60
    return f"{h}:{m:02d}:{x:02d}" if h else f"{m}:{x:02d}"


def tracklist_lines(tracklist: list[dict[str, Any]]) -> list[str]:
    return [f"{ts(t['start_sec'])} {t['title']}" for t in tracklist]


def with_exact_tracklist(description: str, tracklist: list[dict[str, Any]]) -> str:
    """Replace (or append) the tracklist block so timestamps match the real render."""
    lines = tracklist_lines(tracklist)
    if not lines:
        return description
    if TRACKLIST_HEADER in description:
        head, _, rest = description.partition(TRACKLIST_HEADER)
        # drop old timestamp lines right after the header
        tail = rest.split("\n")
        i = 1
        while i < len(tail) and re.match(r"^\s*\d{1,2}:\d{2}(:\d{2})?\s", tail[i]):
            i += 1
        return head + TRACKLIST_HEADER + "\n" + "\n".join(lines) + ("\n" + "\n".join(tail[i:]) if tail[i:] else "")
    sep = "\n\n" if description.strip() else ""
    return f"{description.rstrip()}{sep}{TRACKLIST_HEADER}\n" + "\n".join(lines)


def _size(asset_id: str | None) -> int:
    if not asset_id:
        return 0
    with session_scope() as db:
        a = db.get(Asset, asset_id)
        p = settings.media_dir / a.path if a else None
    return p.stat().st_size if p and p.exists() else 0


def apply_channel_defaults(channel: Channel | None, title: str, description: str, tags: list[str],
                           mood_name: str = "", length_sec: float = 0) -> tuple[str, str, list[str]]:
    """Channel style for publishing: title template, description footer, default tags."""
    if not channel:
        return title, description, tags
    h = int(length_sec // 3600)
    length = f"{h} hour{'s' if h > 1 else ''}" if h else f"{int(length_sec // 60)} min"
    tpl = channel.title_template or "{title}"
    try:
        new_title = tpl.format(title=title, mood=mood_name, length=length, channel=channel.name).strip()
    except (KeyError, IndexError, ValueError):
        new_title = title
    footer = (channel.description_footer or "").strip()
    if footer and footer not in description:
        description = f"{description.rstrip()}\n\n{footer}" if description.strip() else footer
    merged = list(dict.fromkeys([*tags, *(channel.default_tags or [])]))
    return new_title[:100], description, merged


def create_from_render(*, project_id: str, job_id: str, params: dict[str, Any], result: dict[str, Any],
                       tracklist: list[dict[str, Any]]) -> str:
    description = with_exact_tracklist(params.get("description") or "", tracklist)
    title, tags = params.get("title") or "Untitled mix", params.get("tags") or []
    with session_scope() as db:
        channel = db.get(Channel, params["channel_id"]) if params.get("channel_id") else None
        title, description, tags = apply_channel_defaults(channel, title, description, tags,
                                                          params.get("mood_name") or params.get("mood_id") or "", result["duration_sec"])
        c = Content(
            id=new_id(), project_id=project_id, kind="lofi_mix", title=title, channel_id=channel.id if channel else None,
            description=description, tags=tags, mood_id=params.get("mood_id"),
            status="ready", video_asset_id=result["video"]["id"], thumbnail_asset_id=result["thumbnail"]["id"],
            audio_asset_id=result["audio"]["id"], duration_sec=result["duration_sec"],
            size_bytes=_size(result["video"]["id"]), tracklist=tracklist, render_job_id=job_id,
        )
        db.add(c)
        return c.id


def backfill() -> int:
    """Create content records for renders made before content management existed."""
    made = 0
    with session_scope() as db:
        have = {c.render_job_id for c in db.scalars(select(Content))}
        videos = list(db.scalars(select(Asset).where(Asset.kind == "video")))
        rows = []
        for v in videos:
            job_id = (v.meta or {}).get("job_id")
            if not job_id or job_id in have:
                continue
            job = db.get(Job, job_id)
            siblings = {a.kind: a for a in db.scalars(select(Asset).where(Asset.project_id == v.project_id))
                        if (a.meta or {}).get("job_id") == job_id}
            params = dict(job.params) if job else {}
            start, tl = 0.0, []
            for t in params.get("tracks", []):
                tl.append({"title": t["title"], "start_sec": start, "library_track_id": t.get("libraryTrackId")})
                start += t["durationSec"]
            created = job.updated_at if job else v.created_at
            rows.append(Content(
                id=new_id(), project_id=v.project_id, kind="lofi_mix", title=params.get("title") or "Untitled mix",
                description=with_exact_tracklist(params.get("description") or "", tl), tags=params.get("tags") or [],
                mood_id=params.get("mood_id"), status="ready", video_asset_id=v.id,
                thumbnail_asset_id=siblings.get("thumbnail").id if siblings.get("thumbnail") else None,
                audio_asset_id=siblings.get("audio").id if siblings.get("audio") else None,
                duration_sec=v.duration_sec or 0,
                size_bytes=(settings.media_dir / v.path).stat().st_size if (settings.media_dir / v.path).exists() else 0,
                tracklist=tl, render_job_id=job_id, created_at=created or datetime.now(UTC),
            ))
        for r in rows:
            db.add(r)
        made = len(rows)
    return made
