"""Analytics across channels and platforms.

Sources, best first:
  * YouTube Analytics API → exact daily views, watch time, avg view duration, subs gained/lost
  * YouTube Data API      → lifetime totals (snapshotted every sync; daily = difference)
  * Manual entry          → lifetime totals typed in for TikTok / Instagram / Facebook
"""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Channel, Content, DailyMetric, MetricSnapshot, PlatformVideo, new_id
from app.platforms import PLATFORMS, auth_platform
from app.providers import youtube

log = logging.getLogger("lbrich.analytics")
SERIES_KEYS = ("views", "watch_minutes", "likes", "comments", "shares", "subs_net")


def _parse_dt(s: str | None) -> datetime | None:
    if not s:
        return None
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def _utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


# ---------------------------------------------------------------- sync
def sync_channel(db: Session, ch: Channel, days: int = 90) -> dict[str, Any]:
    out: dict[str, Any] = {"channel": ch.name, "videos": 0, "exact_days": 0, "warnings": []}
    if auth_platform(ch.platform) != "youtube" or not youtube.is_connected(ch.id):
        out["warnings"].append("manual platform — enter stats by hand" if not PLATFORMS[ch.platform]["upload"] else "not connected")
        return out
    ov = youtube.channel_overview(ch.id)
    ch.connected, ch.external_id, ch.external_title, ch.avatar_url = True, ov["external_id"], ov["title"], ov["thumbnail"]
    ch.stats = {"subscribers": str(ov["subscribers"]), "videos": str(ov["videos"]), "views": str(ov["views"]),
                "synced_at": datetime.now(UTC).isoformat(), "analytics": youtube.has_analytics(ch.id)}
    db.add(MetricSnapshot(id=new_id(), channel_id=ch.id, views=ov["views"], subscribers=ov["subscribers"], videos=ov["videos"]))
    # Commit before every round of YouTube calls: an open write would lock the database for the whole
    # network round trip and make other jobs' writes (Flow progress, uploads) fail with "database is locked".
    db.commit()

    # Catch videos YouTube rejected or that were deleted after LBRich uploaded them
    for c in db.scalars(select(Content).where(Content.channel_id == ch.id, Content.youtube_video_id.is_not(None))):
        problem = youtube.describe_problem(youtube.video_status(ch.id, c.youtube_video_id))
        if problem:
            c.upload_status, c.upload_error, c.youtube_video_id, c.published_url = "rejected", problem, None, None
            if c.status in ("published", "scheduled"):
                c.status, c.published_at = "ready", None
            out["warnings"].append(f"“{c.title[:40]}”: {problem}")
    by_yt = {c.youtube_video_id: c.id for c in db.scalars(select(Content).where(Content.youtube_video_id.is_not(None)))}
    existing = {v.external_id: v for v in db.scalars(select(PlatformVideo).where(PlatformVideo.channel_id == ch.id))}
    db.commit()
    uploads = list(youtube.list_uploads(ch.id, ov["uploads_playlist"]))
    pvs: list[PlatformVideo] = []
    for v in uploads:
        pv = existing.get(v["external_id"]) or PlatformVideo(id=new_id(), channel_id=ch.id, platform=ch.platform, external_id=v["external_id"])
        pv.title, pv.thumbnail_url, pv.duration_sec = v["title"], v["thumbnail"], v["duration_sec"]
        pv.published_at = _parse_dt(v["published_at"])
        pv.url = f"https://youtu.be/{v['external_id']}"
        pv.views, pv.likes, pv.comments = v["views"], v["likes"], v["comments"]
        pv.content_id = pv.content_id or by_yt.get(v["external_id"])
        db.add(pv)
        db.add(MetricSnapshot(id=new_id(), channel_id=ch.id, platform_video_id=pv.id, views=v["views"], likes=v["likes"], comments=v["comments"]))
        pvs.append(pv)
    out["videos"] = len(pvs)
    # Videos deleted on YouTube drop out of the uploads list: forget them here too (with their stats).
    # Only when the list is complete (under the 200 limit), and only rows the sync made, not hand-entered ones.
    if len(pvs) < 200:
        listed = {pv.external_id for pv in pvs}
        for gone in [v for k, v in existing.items() if k not in listed and v.source in (None, "api")]:
            db.query(MetricSnapshot).filter(MetricSnapshot.platform_video_id == gone.id).delete()
            db.query(DailyMetric).filter(DailyMetric.channel_id == ch.id, DailyMetric.video_key == gone.id).delete()
            db.delete(gone)
            out["removed"] = out.get("removed", 0) + 1
    db.commit()

    if youtube.has_analytics(ch.id):
        end = date.today() - timedelta(days=1)  # today's numbers aren't final yet
        start = end - timedelta(days=days - 1)
        try:
            rows = youtube.daily_report(ch.id, start.isoformat(), end.isoformat())
            recent = sorted(pvs, key=lambda p: p.views, reverse=True)[:40]
            per_video = [(pv.id, youtube.daily_report(ch.id, start.isoformat(), end.isoformat(), pv.external_id)) for pv in recent]
            # all network calls done: now write (one short transaction)
            _store_daily(db, ch.id, "", rows)
            out["exact_days"] = len(rows)
            for key, vrows in per_video:
                _store_daily(db, ch.id, key, vrows)
        except youtube.YouTubeError as e:
            out["warnings"].append(str(e))
            ch.stats = {**ch.stats, "analytics_error": str(e)}
    else:
        out["warnings"].append("Reconnect this channel to allow YouTube Analytics (watch time, exact daily views).")
    db.commit()
    return out


def _store_daily(db: Session, channel_id: str, key: str, rows: list[dict[str, Any]]) -> None:
    have = {d.day: d for d in db.scalars(select(DailyMetric).where(DailyMetric.channel_id == channel_id, DailyMetric.video_key == key))}
    for r in rows:
        d = have.get(r["day"]) or DailyMetric(id=new_id(), channel_id=channel_id, video_key=key, day=r["day"])
        d.views, d.watch_minutes, d.avg_view_sec = int(r.get("views", 0)), float(r.get("estimatedMinutesWatched", 0)), float(r.get("averageViewDuration", 0))
        d.likes, d.comments, d.shares = int(r.get("likes", 0)), int(r.get("comments", 0)), int(r.get("shares", 0))
        d.subs_gained, d.subs_lost = int(r.get("subscribersGained", 0)), int(r.get("subscribersLost", 0))
        db.add(d)


def sync_all(db: Session, progress=None) -> list[dict[str, Any]]:
    chans = list(db.scalars(select(Channel)))
    results = []
    for i, ch in enumerate(chans):
        if progress:
            progress(100 * i / max(1, len(chans)), f"Syncing {ch.name}")
        try:
            results.append(sync_channel(db, ch))
        except Exception as e:  # noqa: BLE001 - one channel failing shouldn't stop the rest
            db.rollback()
            log.exception("sync failed for %s", ch.name)
            results.append({"channel": ch.name, "error": str(e)})
    return results


# ---------------------------------------------------------------- manual entry
def manual_entry(db: Session, *, channel_id: str, captured: datetime, followers: int | None, views: int | None,
                 likes: int | None, comments: int | None, shares: int | None, post: dict[str, Any] | None) -> None:
    pv_id = None
    if post:
        pv = db.get(PlatformVideo, post["id"]) if post.get("id") else None
        if not pv:
            ch = db.get(Channel, channel_id)
            pv = PlatformVideo(id=new_id(), channel_id=channel_id, platform=ch.platform if ch else "manual", source="manual")
        pv.title = post.get("title") or pv.title or "Untitled post"
        pv.url = post.get("url") or pv.url
        pv.content_id = post.get("content_id") or pv.content_id
        if post.get("published_at"):
            pv.published_at = _parse_dt(post["published_at"])
        if pv.content_id and not pv.thumbnail_url:
            from app.models import Asset

            c = db.get(Content, pv.content_id)
            a = db.get(Asset, c.thumbnail_asset_id) if c and c.thumbnail_asset_id else None
            pv.thumbnail_url = f"/media/{a.path}" if a else None
        for k, v in (("views", views), ("likes", likes), ("comments", comments), ("shares", shares)):
            if v is not None:
                setattr(pv, k, v)
        db.add(pv)
        db.flush()
        pv_id = pv.id
    db.add(MetricSnapshot(id=new_id(), channel_id=channel_id, platform_video_id=pv_id, captured_at=captured, source="manual",
                          views=views, likes=likes, comments=comments, shares=shares, subscribers=None if pv_id else followers))
    if not pv_id and followers is not None:
        ch = db.get(Channel, channel_id)
        if ch:
            ch.stats = {**(ch.stats or {}), "subscribers": str(followers)}
    db.commit()


# ---------------------------------------------------------------- series
def _days(start: date, end: date) -> list[str]:
    return [(start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)]


def _empty(days: list[str]) -> dict[str, dict[str, float]]:
    return {d: {k: 0.0 for k in SERIES_KEYS} for d in days}


def _snapshot_deltas(db: Session, channel_id: str, video_id: str | None, days: list[str]) -> dict[str, dict[str, float]]:
    """Estimated daily change from lifetime-total snapshots.

    Each change between two snapshots is spread evenly over the days it covers,
    so gaps between syncs/entries don't show up as fake zero days and spikes.
    """
    q = select(MetricSnapshot).where(MetricSnapshot.channel_id == channel_id)
    q = q.where(MetricSnapshot.platform_video_id == video_id) if video_id else q.where(MetricSnapshot.platform_video_id.is_(None))
    snaps = sorted(db.scalars(q), key=lambda s: _utc(s.captured_at))
    last_by_day: dict[date, MetricSnapshot] = {}
    for s in snaps:
        last_by_day[_utc(s.captured_at).date()] = s
    out = _empty(days)
    in_range = set(days)
    ordered = sorted(last_by_day.items())
    for (d0, a), (d1, b) in zip(ordered, ordered[1:]):
        gap = (d1 - d0).days
        for k, sk in (("views", "views"), ("likes", "likes"), ("comments", "comments"), ("shares", "shares"), ("subs_net", "subscribers")):
            va, vb = getattr(a, sk), getattr(b, sk)
            if va is None or vb is None:
                continue
            delta = float(vb - va) if k == "subs_net" else float(max(0, vb - va))
            for i in range(1, gap + 1):
                day = (d0 + timedelta(days=i)).isoformat()
                if day in in_range:
                    out[day][k] += delta / gap
    return out


def series(db: Session, channel_id: str, video_id: str | None, start: date, end: date) -> tuple[dict[str, dict[str, float]], bool]:
    days = _days(start, end)
    rows = list(db.scalars(select(DailyMetric).where(DailyMetric.channel_id == channel_id, DailyMetric.video_key == (video_id or ""),
                                                     DailyMetric.day >= days[0], DailyMetric.day <= days[-1])))
    if rows:
        out = _empty(days)
        for r in rows:
            out[r.day] = {"views": r.views, "watch_minutes": r.watch_minutes, "likes": r.likes, "comments": r.comments,
                          "shares": r.shares, "subs_net": r.subs_gained - r.subs_lost}
        return out, True
    return _snapshot_deltas(db, channel_id, video_id, days), False


def _sum(ser: dict[str, dict[str, float]]) -> dict[str, float]:
    return {k: sum(v[k] for v in ser.values()) for k in SERIES_KEYS}


def _merge(target: dict[str, dict[str, float]], add: dict[str, dict[str, float]]) -> None:
    for d, v in add.items():
        t = target.setdefault(d, {k: 0.0 for k in SERIES_KEYS})
        for k in SERIES_KEYS:
            t[k] += v[k]


def _range(days: int) -> tuple[date, date, date, date]:
    end = date.today()
    start = end - timedelta(days=days - 1)
    return start, end, start - timedelta(days=days), start - timedelta(days=1)


def _kpis(cur: dict[str, float], prev: dict[str, float]) -> dict[str, Any]:
    def delta(k):
        p = prev[k]
        return None if p == 0 else (cur[k] - p) / abs(p)
    return {k: {"value": cur[k], "prev": prev[k], "change": delta(k)} for k in SERIES_KEYS}


def _as_list(ser: dict[str, dict[str, float]]) -> list[dict[str, Any]]:
    return [{"day": d, **{k: round(v[k], 2) for k in SERIES_KEYS}} for d, v in sorted(ser.items())]


def _video_row(db: Session, pv: PlatformVideo, start: date, end: date) -> dict[str, Any]:
    ser, exact = series(db, pv.channel_id, pv.id, start, end)
    tot = _sum(ser)
    return {"id": pv.id, "channel_id": pv.channel_id, "platform": pv.platform, "title": pv.title, "url": pv.url,
            "thumbnail_url": pv.thumbnail_url, "published_at": pv.published_at, "content_id": pv.content_id,
            "lifetime": {"views": pv.views, "likes": pv.likes, "comments": pv.comments, "shares": pv.shares},
            "range_views": tot["views"], "range_watch_minutes": tot["watch_minutes"], "exact": exact,
            "spark": [round(v["views"]) for _, v in sorted(ser.items())], "source": pv.source}


def channel_summary(db: Session, ch: Channel, days: int) -> dict[str, Any]:
    start, end, pstart, pend = _range(days)
    cur, exact = series(db, ch.id, None, start, end)
    prev, _ = series(db, ch.id, None, pstart, pend)
    st = ch.stats or {}
    return {
        "id": ch.id, "name": ch.name, "platform": ch.platform, "color": ch.color, "avatar_url": ch.avatar_url,
        "niche_id": ch.niche_id, "connected": ch.connected,
        "subscribers": int(st.get("subscribers") or 0) if str(st.get("subscribers") or "").isdigit() else None,
        "lifetime_views": int(st["views"]) if str(st.get("views") or "").isdigit() else None,
        "synced_at": st.get("synced_at"), "has_analytics": bool(st.get("analytics")), "analytics_error": st.get("analytics_error"),
        "manual": not PLATFORMS.get(ch.platform, {}).get("upload", False),
        "exact": exact, "kpis": _kpis(_sum(cur), _sum(prev)),
        "series": _as_list(cur), "spark": [round(v["views"]) for _, v in sorted(cur.items())],
        "video_count": db.query(PlatformVideo).filter(PlatformVideo.channel_id == ch.id).count(),
    }


def overview(db: Session, days: int, platform: str | None = None) -> dict[str, Any]:
    start, end, pstart, pend = _range(days)
    chans = [c for c in db.scalars(select(Channel)) if not platform or c.platform == platform]
    total_cur: dict[str, dict[str, float]] = {}
    total_prev: dict[str, dict[str, float]] = {}
    by_platform: dict[str, dict[str, Any]] = {}
    rows = []
    any_estimated = False
    for ch in chans:
        s = channel_summary(db, ch, days)
        rows.append({k: v for k, v in s.items() if k != "series"})
        cur, _ = series(db, ch.id, None, start, end)
        prev, _ = series(db, ch.id, None, pstart, pend)
        _merge(total_cur, cur)
        _merge(total_prev, prev)
        any_estimated |= not s["exact"]
        p = by_platform.setdefault(ch.platform, {"platform": ch.platform, "channels": 0, "views": 0.0, "subscribers": 0})
        p["channels"] += 1
        p["views"] += s["kpis"]["views"]["value"]
        p["subscribers"] += s["subscribers"] or 0
    if not total_cur:
        total_cur, total_prev = _empty(_days(start, end)), _empty(_days(pstart, pend))
    ids = [c.id for c in chans]
    vids = list(db.scalars(select(PlatformVideo).where(PlatformVideo.channel_id.in_(ids)))) if ids else []
    top = sorted((_video_row(db, v, start, end) for v in vids), key=lambda r: (r["range_views"], r["lifetime"]["views"]), reverse=True)[:10]
    published = sum(1 for v in vids if v.published_at and _utc(v.published_at).date() >= start)
    return {
        "range": {"start": start.isoformat(), "end": end.isoformat(), "days": days},
        "kpis": _kpis(_sum(total_cur), _sum(total_prev)),
        "subscribers": sum(r["subscribers"] or 0 for r in rows),
        "published": published,
        "series": _as_list(total_cur),
        "channels": sorted(rows, key=lambda r: r["kpis"]["views"]["value"], reverse=True),
        "platforms": sorted(by_platform.values(), key=lambda p: p["views"], reverse=True),
        "top_videos": top,
        "estimated": any_estimated,
    }


def channel_detail(db: Session, ch: Channel, days: int) -> dict[str, Any]:
    start, end, _, _ = _range(days)
    s = channel_summary(db, ch, days)
    vids = list(db.scalars(select(PlatformVideo).where(PlatformVideo.channel_id == ch.id)))
    s["videos"] = sorted((_video_row(db, v, start, end) for v in vids),
                         key=lambda r: (_utc(r["published_at"]) if r["published_at"] else datetime.min.replace(tzinfo=UTC)), reverse=True)
    s["range"] = {"start": start.isoformat(), "end": end.isoformat(), "days": days}
    return s


def video_detail(db: Session, pv: PlatformVideo, days: int) -> dict[str, Any]:
    start, end, pstart, pend = _range(days)
    cur, exact = series(db, pv.channel_id, pv.id, start, end)
    prev, _ = series(db, pv.channel_id, pv.id, pstart, pend)
    rows = list(db.scalars(select(DailyMetric).where(DailyMetric.video_key == pv.id, DailyMetric.day >= start.isoformat())))
    watched = [r for r in rows if r.views]
    avg_view = sum(r.avg_view_sec * r.views for r in watched) / max(1, sum(r.views for r in watched)) if watched else None
    ch = db.get(Channel, pv.channel_id)
    snaps = list(db.scalars(select(MetricSnapshot).where(MetricSnapshot.platform_video_id == pv.id).order_by(MetricSnapshot.captured_at.desc()).limit(20)))
    base = _video_row(db, pv, start, end)
    return {
        **base, "duration_sec": pv.duration_sec, "exact": exact, "kpis": _kpis(_sum(cur), _sum(prev)), "series": _as_list(cur),
        "avg_view_sec": avg_view, "avg_view_pct": (avg_view / pv.duration_sec) if avg_view and pv.duration_sec else None,
        "channel": {"id": ch.id, "name": ch.name, "platform": ch.platform, "color": ch.color} if ch else None,
        "range": {"start": start.isoformat(), "end": end.isoformat(), "days": days},
        "history": [{"at": s.captured_at, "views": s.views, "likes": s.likes, "comments": s.comments, "shares": s.shares, "source": s.source} for s in snaps],
    }
