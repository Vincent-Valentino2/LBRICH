"""Move whole projects (explainer, cinematic, lo-fi) to a Bin, restore them, or delete them for good.

Moving to the Bin changes nothing on disk: the project is only hidden. "Delete forever" removes the working
files (script, voice, pictures, clips, renders) and LBRich's copies of its finished videos. A finished video
that is already on YouTube is never deleted there; its LBRich record goes to the Finished-videos Bin instead,
so the link to it isn't lost until you empty that Bin.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Asset, Content, ExplainerProject, Job, ProjectBin, now

FORMATS = ("explainer", "cinematic", "lofi")


class BinError(RuntimeError):
    pass


def key(fmt: str, pid: str) -> str:
    return f"{fmt}:{pid}"


def content_pid(fmt: str, pid: str) -> str:
    """The project id its finished videos (Content rows) and their files use."""
    return pid if fmt == "lofi" else f"{fmt}-{pid}"


def binned_keys(db: Session) -> set[str]:
    return {b.id for b in db.scalars(select(ProjectBin))}


def _work_dirs(fmt: str, pid: str) -> list[Path]:
    """The project's own working folders (not its finished videos)."""
    if fmt == "explainer":
        from app import explainer as ex

        try:
            return [Path(ex.store(pid).dir)]
        except FileNotFoundError:
            return []
    if fmt == "cinematic":
        from app import cinematic as cin

        d = cin._dir(pid)
        return [d] if d.exists() else []
    return []


def _check_exists(fmt: str, pid: str, db: Session) -> None:
    if fmt not in FORMATS:
        raise BinError(f"Unknown format {fmt!r}")
    if fmt == "lofi":
        if not db.scalar(select(Content.id).where(Content.project_id == pid).limit(1)) and \
                not (settings.media_dir / "projects" / pid).exists():
            raise BinError("No such project")
    elif not _work_dirs(fmt, pid):
        raise BinError("No such project")


def _running_job(db: Session, fmt: str, pid: str) -> Job | None:
    cpid = content_pid(fmt, pid)
    for j in db.scalars(select(Job).where(Job.status.in_(["queued", "running"]))):
        if j.project_id in (cpid, pid) or (j.params or {}).get("id") == pid or (j.params or {}).get("pid") == pid:
            return j
    return None


def _size(paths: list[Path]) -> int:
    total = 0
    for p in paths:
        if p.is_file():
            total += p.stat().st_size
        elif p.is_dir():
            total += sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
    return total


def _published(c: Content) -> bool:
    return bool(c.youtube_video_id or c.published_url or c.status == "published")


def preview(db: Session, fmt: str, pid: str) -> dict[str, Any]:
    """What "Delete forever" would remove."""
    _check_exists(fmt, pid, db)
    cpid = content_pid(fmt, pid)
    rows = list(db.scalars(select(Content).where(Content.project_id == cpid)))
    out_dir = settings.media_dir / "projects" / cpid
    return {
        "size_bytes": _size(_work_dirs(fmt, pid) + [out_dir]),
        "videos": len([c for c in rows if not _published(c)]),
        "published_kept": len([c for c in rows if _published(c)]),
        "scheduled": len([c for c in rows if c.status == "scheduled" and c.deleted_at is None]),
        "running_job": (j := _running_job(db, fmt, pid)) and {"id": j.id, "type": j.type, "message": j.message},
    }


def move_to_bin(db: Session, fmt: str, pid: str, title: str = "", cover: str | None = None) -> None:
    _check_exists(fmt, pid, db)
    if _running_job(db, fmt, pid):
        raise BinError("A job for this project is still running: wait for it to finish first")
    cpid = content_pid(fmt, pid)
    sched = db.scalar(select(Content.id).where(Content.project_id == cpid, Content.status == "scheduled",
                                               Content.deleted_at.is_(None)).limit(1))
    if sched:
        raise BinError("This project has a video scheduled to go out: unschedule it in Finished videos first")
    b = db.get(ProjectBin, key(fmt, pid)) or ProjectBin(id=key(fmt, pid), format=fmt, project_id=pid)
    b.title, b.cover, b.binned_at = title or b.title or pid, cover, now()
    db.add(b)
    db.commit()


def restore(db: Session, fmt: str, pid: str) -> None:
    b = db.get(ProjectBin, key(fmt, pid))
    if b:
        db.delete(b)
        db.commit()


def delete_forever(db: Session, fmt: str, pid: str) -> dict[str, Any]:
    from app.routers.api import _purge_content

    b = db.get(ProjectBin, key(fmt, pid))
    if not b:
        raise BinError("Move it to the Bin first")
    if _running_job(db, fmt, pid):
        raise BinError("A job for this project is still running: wait for it to finish first")
    cpid = content_pid(fmt, pid)
    freed = _size(_work_dirs(fmt, pid) + [settings.media_dir / "projects" / cpid])
    kept_assets: set[str] = set()
    purged = kept = 0
    for c in list(db.scalars(select(Content).where(Content.project_id == cpid))):
        if _published(c):  # on YouTube: keep the record (in the Finished-videos Bin) so its link isn't lost
            c.deleted_at = c.deleted_at or now()
            kept_assets |= {c.video_asset_id, c.thumbnail_asset_id, c.audio_asset_id} - {None}
            kept += 1
        else:
            _purge_content(db, c)
            purged += 1
    for a in list(db.scalars(select(Asset).where(Asset.project_id == cpid))):
        if a.id not in kept_assets:
            (settings.media_dir / a.path).unlink(missing_ok=True)
            db.delete(a)
    for d in _work_dirs(fmt, pid):
        shutil.rmtree(d, ignore_errors=True)
    out_dir = settings.media_dir / "projects" / cpid
    if out_dir.exists() and not kept_assets:
        shutil.rmtree(out_dir, ignore_errors=True)
    if fmt == "explainer" and (ep := db.get(ExplainerProject, pid)):
        db.delete(ep)
    db.delete(b)
    db.commit()
    return {"freed_bytes": freed, "videos_deleted": purged, "published_kept": kept}
