"""What each brand needs: counts, the next post, projects in progress, account problems, and the week's goal."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import media_url
from app.models import Asset, Brand, Channel, Content
from app.platforms import PLATFORMS, auth_platform
from app.publishing import publish_state

LONG_KINDS = {"lofi_mix", "explainer_long", "cinematic_long"}


def _aware(d: datetime | None) -> datetime | None:
    return d if d is None or d.tzinfo else d.replace(tzinfo=UTC)


def _week_bounds() -> tuple[datetime, datetime]:
    """Monday 00:00 to next Monday, in this computer's time zone."""
    local = datetime.now().astimezone()
    start = (local - timedelta(days=local.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    return start.astimezone(UTC), (start + timedelta(days=7)).astimezone(UTC)


def _problems(db: Session, channels: list[Channel]) -> list[dict[str, Any]]:
    from app.providers import social, youtube

    out = []
    for ch in channels:
        info = PLATFORMS.get(ch.platform, {})
        name = info.get("name", ch.platform)
        yt = auth_platform(ch.platform) == "youtube"
        signed_in = youtube.is_connected(ch.id) if yt else social.is_connected(ch.id)
        if info.get("upload") and not signed_in:
            out.append({"channel_id": ch.id, "platform": ch.platform, "kind": "sign_in",
                        "message": f"{name} isn't signed in, so videos can't be posted there automatically.", "fix": "Sign in"})
        err = (ch.stats or {}).get("error")
        if err:
            out.append({"channel_id": ch.id, "platform": ch.platform, "kind": "error", "message": f"{name}: {err}", "fix": "Open"})
    return out


def summaries(db: Session) -> dict[str, dict[str, Any]]:
    from app.routers.overview import projects as all_projects

    now = datetime.now(UTC)
    week_start, week_end = _week_bounds()
    projects = all_projects(db)
    out: dict[str, dict[str, Any]] = {}
    for b in db.scalars(select(Brand)).all():
        channels = list(db.scalars(select(Channel).where(Channel.brand_id == b.id)))
        ids = {c.id for c in channels}
        rows = list(db.scalars(select(Content).where(Content.channel_id.in_(ids), Content.deleted_at.is_(None)))) if ids else []
        by_ch = {c.id: c for c in channels}

        upcoming = sorted((c for c in rows if c.status == "scheduled" and c.scheduled_at and _aware(c.scheduled_at) > now),
                          key=lambda c: _aware(c.scheduled_at))
        nxt = None
        if upcoming:
            c = upcoming[0]
            a = db.get(Asset, c.thumbnail_asset_id) if c.thumbnail_asset_id else None
            nxt = {"id": c.id, "title": c.title, "when": _aware(c.scheduled_at).isoformat(), "short": c.kind not in LONG_KINDS,
                   "thumbnail_url": media_url(a.path) if a else None, "publish": publish_state(c, by_ch.get(c.channel_id))}

        def in_week(c: Content) -> bool:
            t = _aware(c.published_at if c.status == "published" else c.scheduled_at)
            return bool(t and week_start <= t < week_end and c.status in ("scheduled", "published"))

        week = [c for c in rows if in_week(c)]
        goal = {k: int(v) for k, v in (b.goal or {}).items() if v}
        stuck = [c for c in rows if c.status == "scheduled"
                 and publish_state(c, by_ch.get(c.channel_id))["state"] in ("needs_signin", "no_channel", "manual", "too_late", "failed")]
        brand_projects = [p for p in projects if p["channel_id"] in ids and p["stage"] != "finished"]
        out[b.id] = {
            "ready": sum(1 for c in rows if c.status == "ready"),
            "scheduled_week": sum(1 for c in week if c.status == "scheduled"),
            "scheduled_total": len(upcoming),
            "published_30d": sum(1 for c in rows if c.status == "published" and c.published_at
                                 and _aware(c.published_at) > now - timedelta(days=30)),
            "next": nxt,
            "in_progress": [{k: p[k] for k in ("id", "format", "title", "href", "stage", "next", "progress", "cover")} for p in brand_projects[:5]],
            "in_progress_total": len(brand_projects),
            "problems": _problems(db, channels),
            "stuck": len(stuck),
            "goal": goal,
            "week": {"long": sum(1 for c in week if c.kind in LONG_KINDS), "short": sum(1 for c in week if c.kind not in LONG_KINDS),
                     "start": week_start.isoformat(), "end": week_end.isoformat()},
        }
    return out
