from __future__ import annotations

from typing import Any

from app.config import settings
from app.jobs import JobContext, handler
import math

from sqlalchemy import func, select

from app.db import session_scope
from app.library import MOOD_PROMPTS, add_track
from app.models import LibraryTrack
from app.providers import flow_music
from app.providers.flow import FlowError
from app.schemas import LibraryTrackOut


@handler("music.flow", queue="browser")
def generate_songs(ctx: JobContext, p: dict[str, Any]) -> dict[str, Any]:
    mood = p["mood_id"]
    prompt = p.get("prompt") or MOOD_PROMPTS.get(mood) or f"instrumental {mood} lo-fi"
    tmp = settings.media_dir / "tmp" / ctx.job_id
    songs = flow_music.generate(prompt, p.get("count", 2), tmp, on_progress=ctx.progress)
    ctx.progress(96, "Adding to library")
    rows = [add_track(mood_id=mood, src=path, title=title, source="flow_music", prompt=prompt) for path, title in songs]
    return {"tracks": [LibraryTrackOut.model_validate(r).model_dump(mode="json") for r in rows]}


def library_seconds(mood: str) -> float:
    with session_scope() as db:
        return float(db.scalar(select(func.coalesce(func.sum(LibraryTrack.duration_sec), 0)).where(LibraryTrack.mood_id == mood)) or 0)


@handler("music.flow.fill", queue="browser")
def fill_library(ctx: JobContext, p: dict[str, Any]) -> dict[str, Any]:
    """Generate Flow Music songs in batches until the mood's library holds `minutes` of music.

    Stops cleanly (keeping everything made so far) on Flow Music limits or
    repeated failures, so it can be resumed later with the same button.
    """
    mood = p["mood_id"]
    target = p["minutes"] * 60
    batch = p.get("batch_size", 4)
    prompt = p.get("prompt") or MOOD_PROMPTS.get(mood) or f"instrumental {mood} lo-fi"
    start = library_seconds(mood)
    added: list[dict[str, Any]] = []
    stopped: str | None = None
    failures = 0
    max_batches = math.ceil(max(0, target - start) / flow_music.AVG_SONG_SEC / batch) + 3

    for b in range(max_batches):
        have = library_seconds(mood)
        if have >= target:
            break
        need = max(1, min(batch, math.ceil((target - have) / flow_music.AVG_SONG_SEC)))
        base = 100 * (have - start) / max(1, target - start)

        def say(pct: float, msg: str, _b=b, _base=base, _have=have) -> None:
            span = 100 * need * flow_music.AVG_SONG_SEC / max(1, target - start)
            ctx.progress(min(99, _base + span * pct / 100),
                         f"Batch {_b + 1}: {msg} · library {int(_have // 60)}/{p['minutes']} min")

        try:
            songs = flow_music.generate(prompt, need, settings.media_dir / "tmp" / f"{ctx.job_id}-{b}", on_progress=say)
        except flow_music.FlowMusicLimit as e:
            stopped = str(e)
            break
        except FlowError as e:
            failures += 1
            if failures >= 2:
                stopped = f"Stopped after repeated errors: {e}"
                break
            continue
        failures = 0
        for path, title in songs:
            row = add_track(mood_id=mood, src=path, title=title, source="flow_music", prompt=prompt)
            added.append(LibraryTrackOut.model_validate(row).model_dump(mode="json"))

    have = library_seconds(mood)
    msg = f"Library now {int(have // 60)} min ({len(added)} new songs)"
    if stopped:
        msg = f"{stopped} — kept {len(added)} new songs; library {int(have // 60)}/{p['minutes']} min"
    ctx.progress(100, msg)
    return {"tracks": added, "library_minutes": round(have / 60, 1), "target_minutes": p["minutes"], "stopped": stopped}
