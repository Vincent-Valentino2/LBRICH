"""One list of every project, whatever its format, with its stage, next step and finished videos."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import cinematic as cin
from app import project_bin as pbin
from app.db import get_db
from app.models import Asset, Content, ExplainerProject, ProjectBin

router = APIRouter(prefix="/api/overview")

LONG_KINDS = {"lofi_mix", "explainer_long", "cinematic_long"}


def _media_url(path: str | None) -> str | None:
    return f"/media/{path}" if path else None


def _outputs(rows: list[Content]) -> dict[str, Any]:
    live = [c for c in rows if c.deleted_at is None]
    return {"long": sum(1 for c in live if c.kind in LONG_KINDS), "short": sum(1 for c in live if c.kind not in LONG_KINDS),
            "scheduled": sum(1 for c in live if c.status == "scheduled"), "published": sum(1 for c in live if c.status == "published")}


def _thumb(db: Session, rows: list[Content]) -> str | None:
    """The newest long video's thumbnail, else any thumbnail."""
    for c in sorted((c for c in rows if c.deleted_at is None and c.thumbnail_asset_id),
                    key=lambda c: (c.kind in LONG_KINDS, c.created_at), reverse=True):
        a = db.get(Asset, c.thumbnail_asset_id)
        if a:
            return _media_url(a.path)
    return None


def explainer_items(db: Session, by_pid: dict[str, list[Content]]) -> list[dict[str, Any]]:
    from app import explainer as ex
    from app.routers.explainers import _ch, _url

    out = []
    for st in ex.pstore.all_projects():
        try:
            ep, ch = _ch(db, st.id)
            s = ex.project_summary(st, ch)
            p = st.load()
        except Exception:  # noqa: BLE001 - one broken project shouldn't hide the rest
            continue
        cpid = f"explainer-{st.id}"
        rows = by_pid.get(cpid, [])
        outs = _outputs(rows)
        blockers = (s.get("status") or {}).get("blockers") or []
        cover = _thumb(db, rows)
        if not cover:
            thumb = next((o for o in p.outputs.values() if o.kind == "thumb"), None)
            cover = _url(st, thumb.file) if thumb else None
        if not cover:
            slot = next((sl for sl in p.images.values() if sl.current()), None)
            cover = _url(st, slot.current().file) if slot else None
        pics, beats = s.get("pictures", 0), s.get("beats", 0)
        if outs["long"] or outs["short"]:
            stage, nxt = "finished", "Schedule it in Finished videos" if not (outs["scheduled"] or outs["published"]) else "Out or scheduled"
        elif pics < beats:
            stage, nxt = "pictures", f"Draw {beats - pics} pictures"
        elif blockers:
            stage, nxt = "making", blockers[0]
        else:
            stage, nxt = "ready", "Render the videos"
        out.append({
            "id": st.id, "format": "explainer", "title": s.get("title") or st.id, "cover": cover, "href": f"/explainers/{st.id}",
            "channel_id": ep.channel_id if ep else None, "stage": stage, "next": nxt,
            "progress": 1.0 if stage == "finished" else round(0.8 * (pics / beats if beats else 0) + (0.2 if stage == "ready" else 0), 2),
            "updated": s.get("updated") or "", "content_project_id": cpid, "outputs": outs,
            "meta": f"{s.get('items', 0)} items · {beats} beats · {' + '.join(l.upper() for l in s.get('langs') or [])}",
        })
    return out


def cinematic_items(by_pid: dict[str, list[Content]]) -> list[dict[str, Any]]:
    out = []
    for slug in cin.all_ids():
        try:
            s = cin.summary(slug)
            story = cin.load_story(slug)
        except Exception:  # noqa: BLE001
            continue
        cpid = f"cinematic-{slug}"
        outs = _outputs(by_pid.get(cpid, []))
        sheets_left = sum(1 for p in s["pictures"] if p["group"] == "sheet" and not p["url"])
        pics_left = s["counts"]["total"] - s["counts"]["done"]
        clips_left = s["clip_counts"]["total"] - s["clip_counts"]["done"]
        if s["final"]:
            stage, nxt = "finished", "Schedule it in Finished videos" if not (outs["scheduled"] or outs["published"]) else "Out or scheduled"
        elif not s["shot_total"] or s["problems"]:
            stage = "writing"
            nxt = "Write the scenes" if not s["shot_total"] else f"Fill in {len(s['problems'])} thing{'s' if len(s['problems']) != 1 else ''} in the story"
        elif sheets_left or pics_left:
            stage, nxt = "pictures", "Draw the faces" if sheets_left else f"Draw {pics_left} pictures"
        elif clips_left:
            stage, nxt = "making", f"Make {clips_left} clips"
        elif not s["cut"]:
            stage, nxt = "making", "Narrate and cut"
        else:
            stage, nxt = "ready", "Make the final edit"
        steps = [bool(s["shot_total"]) and not s["problems"], s["counts"]["total"] > 0 and pics_left == 0,
                 s["clip_counts"]["total"] > 0 and clips_left == 0, bool(s["cut"]), bool(s["final"])]
        cover = next((p["url"] for p in s["pictures"] if p["group"] == "thumbnail" and p["url"]), None) or \
            next((p["url"] for p in s["pictures"] if p["group"] == "shot" and p["url"]), None)
        f = cin._dir(slug) / "story.json"
        out.append({
            "id": slug, "format": "cinematic", "title": s["title"], "cover": cover, "href": f"/cinematic/{slug}",
            "channel_id": story.get("channel_id"), "stage": stage, "next": nxt, "progress": round(sum(steps) / len(steps), 2),
            "updated": __import__("datetime").datetime.fromtimestamp(f.stat().st_mtime, __import__("datetime").timezone.utc).isoformat(),
            "content_project_id": cpid, "outputs": outs,
            "meta": f"{len(s['scenes'])} scenes · {s['shot_total']} shots" + (f" · {s['genre']}" if s.get("genre") else ""),
        })
    return out


def _lofi(db: Session, by_pid: dict[str, list[Content]]) -> list[dict[str, Any]]:
    out = []
    for pid, rows in by_pid.items():
        live = [c for c in rows if c.deleted_at is None and c.kind == "lofi_mix"]
        if not live:
            continue
        newest = max(live, key=lambda c: c.created_at)
        outs = _outputs(rows)
        out.append({
            "id": pid, "format": "lofi", "title": newest.title, "cover": _thumb(db, rows), "href": f"/content?project={pid}",
            # No editor for a mix: the card opens this video's details in place instead of leaving the page.
            "open_content_id": newest.id,
            "channel_id": newest.channel_id, "stage": "finished",
            "next": "Schedule it in Finished videos" if not (outs["scheduled"] or outs["published"]) else "Out or scheduled",
            "progress": 1.0, "updated": newest.created_at.isoformat(), "content_project_id": pid, "outputs": outs,
            "meta": f"{len(live)} mix{'es' if len(live) != 1 else ''}" + (f" · {newest.mood_id}" if newest.mood_id else ""),
        })
    return out


@router.get("/projects")
def projects(db: Session = Depends(get_db)):
    by_pid: dict[str, list[Content]] = {}
    for c in db.query(Content).all():
        by_pid.setdefault(c.project_id, []).append(c)
    items = explainer_items(db, by_pid) + cinematic_items(by_pid) + _lofi(db, by_pid)
    binned = pbin.binned_keys(db)
    items = [i for i in items if pbin.key(i["format"], i["id"]) not in binned]
    return sorted(items, key=lambda x: x["updated"] or "", reverse=True)


# ---------------- Bin: move whole projects out of the way, restore them, or delete them for good ----------------
def _bin_call(fn, *a):
    try:
        return fn(*a)
    except pbin.BinError as e:
        raise HTTPException(409, str(e)) from e


@router.get("/bin")
def bin_list(db: Session = Depends(get_db)):
    from sqlalchemy import select

    rows = db.scalars(select(ProjectBin).order_by(ProjectBin.binned_at.desc()))
    return [{"id": b.project_id, "format": b.format, "title": b.title, "cover": b.cover, "binned_at": b.binned_at.isoformat()}
            for b in rows]


@router.post("/projects/{fmt}/{pid}/bin", status_code=204)
def bin_project(fmt: str, pid: str, db: Session = Depends(get_db)):
    """Move to the Bin: hidden everywhere, nothing deleted."""
    by_pid: dict[str, list[Content]] = {}
    cpid = pbin.content_pid(fmt, pid)
    by_pid[cpid] = list(db.query(Content).filter(Content.project_id == cpid))
    item = None
    try:  # remember its title and cover for the Bin list
        items = (explainer_items(db, by_pid) if fmt == "explainer" else cinematic_items(by_pid) if fmt == "cinematic"
                 else _lofi(db, by_pid))
        item = next((i for i in items if i["id"] == pid), None)
    except Exception:  # noqa: BLE001
        pass
    _bin_call(pbin.move_to_bin, db, fmt, pid, (item or {}).get("title", pid), (item or {}).get("cover"))


@router.post("/projects/{fmt}/{pid}/restore", status_code=204)
def restore_project(fmt: str, pid: str, db: Session = Depends(get_db)):
    pbin.restore(db, fmt, pid)


@router.get("/projects/{fmt}/{pid}/delete-preview")
def delete_preview(fmt: str, pid: str, db: Session = Depends(get_db)):
    return _bin_call(pbin.preview, db, fmt, pid)


@router.delete("/projects/{fmt}/{pid}")
def delete_project_forever(fmt: str, pid: str, db: Session = Depends(get_db)):
    """Only from the Bin. Deletes the working files and LBRich's copies of its unpublished videos."""
    return _bin_call(pbin.delete_forever, db, fmt, pid)
